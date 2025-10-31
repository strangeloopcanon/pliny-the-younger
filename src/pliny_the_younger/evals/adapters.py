"""Provider adapters for the LLM evaluation runner."""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Tuple, Type

from .prompts import ACTION_SCHEMA


class AdapterError(Exception):
    """Base adapter exception with retry metadata."""

    def __init__(self, message: str, *, retryable: bool = False, metadata: Optional[Dict[str, Any]] = None):
        super().__init__(message)
        self.retryable = retryable
        self.metadata = metadata or {}


class InvalidResponseError(AdapterError):
    """Raised when a provider returns an unparsable or invalid JSON payload."""

    def __init__(
        self,
        message: str,
        *,
        raw_text: str,
        attempt: int,
        metadata: Optional[Dict[str, Any]] = None,
    ):
        meta = {"raw_text": raw_text, "attempt": attempt}
        if metadata:
            meta.update(metadata)
        super().__init__(message, retryable=False, metadata=meta)
        self.raw_text = raw_text
        self.attempt = attempt


@dataclass
class AdapterResponse:
    """Structured decision returned from a provider."""

    decision: Dict[str, Any]
    raw_text: str
    usage: Optional[Dict[str, Any]] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


class LLMAdapter:
    """Common adapter functionality shared across providers."""

    provider: str = "base"

    def __init__(
        self,
        model: str,
        *,
        strict_json: bool = True,
        max_retries: int = 3,
        retry_backoff: float = 1.5,
    ):
        self.model = model
        self.strict_json = strict_json
        self.max_retries = max_retries
        self.retry_backoff = retry_backoff

    # Public API ---------------------------------------------------------
    def generate_action(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        schema: Optional[Dict[str, Any]] = None,
        session_id: Optional[str] = None,
    ) -> AdapterResponse:
        """Call the provider and return a parsed decision."""

        last_error: Optional[AdapterError] = None
        for attempt in range(1, self.max_retries + 1):
            try:
                raw_text, metadata = self._call_provider(
                    system_prompt,
                    user_prompt,
                    schema if self.strict_json else None,
                    session_id=session_id,
                )
            except AdapterError as exc:  # transport / API error
                last_error = exc
                if exc.retryable and attempt < self.max_retries:
                    time.sleep(self.retry_backoff ** attempt)
                    continue
                raise

            try:
                decision = self._parse_decision(raw_text, attempt=attempt)
                return AdapterResponse(decision=decision, raw_text=raw_text, usage=metadata.get("usage"), metadata=metadata)
            except InvalidResponseError as exc:
                last_error = exc
                if attempt < self.max_retries:
                    # Give the model another chance by sending the same prompt again.
                    time.sleep(self.retry_backoff ** attempt)
                    continue
                raise
        # Should not reach here, but guard just in case
        if last_error:
            raise last_error
        raise AdapterError("provider call failed with unknown error")

    # Internals ----------------------------------------------------------
    def _call_provider(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: Optional[Dict[str, Any]],
        *,
        session_id: Optional[str] = None,
    ) -> Tuple[str, Dict[str, Any]]:
        raise NotImplementedError

    def _parse_decision(self, raw_text: str, *, attempt: int) -> Dict[str, Any]:
        try:
            data = json.loads(raw_text)
        except json.JSONDecodeError:
            match = re.search(r"\{[\s\S]*\}", raw_text)
            if not match:
                raise InvalidResponseError("model returned non-JSON response", raw_text=raw_text, attempt=attempt)
            try:
                data = json.loads(match.group(0))
            except json.JSONDecodeError as exc:
                raise InvalidResponseError(
                    f"model returned invalid JSON: {exc}",
                    raw_text=raw_text,
                    attempt=attempt,
                ) from exc

        action = data.get("action")
        if action not in {"run_step", "finish"}:
            raise InvalidResponseError(
                "response missing valid 'action' field",
                raw_text=raw_text,
                attempt=attempt,
            )
        if action == "run_step" and not isinstance(data.get("id"), int):
            raise InvalidResponseError(
                "run_step response must include integer 'id'",
                raw_text=raw_text,
                attempt=attempt,
            )
        return data

    @staticmethod
    def _normalize_usage(usage: Any) -> Optional[Dict[str, Any]]:
        if usage is None:
            return None
        if isinstance(usage, dict):
            return usage
        if hasattr(usage, "model_dump"):
            try:
                return usage.model_dump()
            except Exception:  # pragma: no cover - defensive
                pass
        if hasattr(usage, "to_dict"):
            try:
                return usage.to_dict()
            except Exception:  # pragma: no cover - defensive
                pass
        try:
            return json.loads(json.dumps(usage, default=str))
        except Exception:  # pragma: no cover - defensive
            return {"raw": str(usage)}

    # Factory helpers ----------------------------------------------------
    @classmethod
    def from_env(cls, model: str, **kwargs) -> "LLMAdapter":
        raise NotImplementedError


class OpenAIAdapter(LLMAdapter):
    provider = "openai"

    def __init__(
        self,
        model: str,
        *,
        api_key: Optional[str] = None,
        strict_json: bool = True,
        max_retries: int = 3,
        retry_backoff: float = 1.5,
        temperature: Optional[float] = None,
        max_output_tokens: Optional[int] = 512,
    ):
        super().__init__(
            model,
            strict_json=strict_json,
            max_retries=max_retries,
            retry_backoff=retry_backoff,
        )
        try:
            from openai import OpenAI
            from openai import APIError, APIConnectionError, RateLimitError
        except ImportError as exc:  # pragma: no cover - dependency not installed
            raise AdapterError("openai package is not installed") from exc

        self._OpenAI = OpenAI
        self._api_errors = (APIError, APIConnectionError, RateLimitError)
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        if not self.api_key:
            raise AdapterError("OPENAI_API_KEY is not set in the environment")
        self.temperature = temperature
        self.max_output_tokens = max_output_tokens

    def _call_provider(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: Optional[Dict[str, Any]],
        *,
        session_id: Optional[str] = None,
    ) -> Tuple[str, Dict[str, Any]]:
        client = self._OpenAI(api_key=self.api_key)
        request = {
            "model": self.model,
            "input": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if self.temperature is not None:
            request["temperature"] = self.temperature
        if self.max_output_tokens is not None:
            request["max_output_tokens"] = self.max_output_tokens
        if schema:
            request["response_format"] = {"type": "json_schema", "json_schema": schema}

        try:
            response = client.responses.create(**request)
            try:
                text = response.output_text
            except AttributeError:
                text = str(response)
            metadata: Dict[str, Any] = {
                "usage": self._normalize_usage(getattr(response, "usage", None)),
                "response_id": getattr(response, "id", None),
            }
            return text, metadata
        except self._api_errors as exc:  # pragma: no cover - realtime API failures
            raise AdapterError(str(exc), retryable=True) from exc
        except TypeError as exc:
            if "response_format" in str(exc):
                request.pop("response_format", None)
                response = client.responses.create(**request)
                try:
                    text = response.output_text
                except AttributeError:
                    text = str(response)
                metadata = {
                    "usage": self._normalize_usage(getattr(response, "usage", None)),
                    "response_id": getattr(response, "id", None),
                    "response_format": "omitted",
                }
                return text, metadata
            raise AdapterError(str(exc)) from exc

    @classmethod
    def from_env(
        cls,
        model: str,
        *,
        strict_json: bool = True,
        **kwargs,
    ) -> "OpenAIAdapter":
        return cls(
            model,
            api_key=kwargs.get("api_key"),
            strict_json=strict_json,
            max_retries=kwargs.get("max_retries", 3),
            retry_backoff=kwargs.get("retry_backoff", 1.5),
            temperature=kwargs.get("temperature"),
            max_output_tokens=kwargs.get("max_output_tokens"),
        )


class AnthropicAdapter(LLMAdapter):
    provider = "anthropic"
    MODEL_ALIASES = {
        "claude-4-sonnet": "claude-sonnet-4-20250514",
        "claude-4-sonnet-latest": "claude-sonnet-4-5-20250929",
    }

    def __init__(
        self,
        model: str,
        *,
        api_key: Optional[str] = None,
        strict_json: bool = True,
        max_retries: int = 3,
        retry_backoff: float = 1.5,
        temperature: Optional[float] = None,
        max_output_tokens: int = 512,
    ):
        resolved_model = self.MODEL_ALIASES.get(model, model)
        super().__init__(
            resolved_model,
            strict_json=strict_json,
            max_retries=max_retries,
            retry_backoff=retry_backoff,
        )
        try:
            import anthropic
        except ImportError as exc:  # pragma: no cover
            raise AdapterError("anthropic package is not installed") from exc
        self._anthropic = anthropic
        self.api_key = api_key or os.getenv("ANTHROPIC_API_KEY")
        if not self.api_key:
            raise AdapterError("ANTHROPIC_API_KEY is not set in the environment")
        self.temperature = temperature
        self.max_output_tokens = max_output_tokens

    def _call_provider(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: Optional[Dict[str, Any]],
        *,
        session_id: Optional[str] = None,
    ) -> Tuple[str, Dict[str, Any]]:
        client = self._anthropic.Anthropic(api_key=self.api_key)
        kwargs = {
            "model": self.model,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
            "max_tokens": self.max_output_tokens,
        }
        if self.temperature is not None:
            kwargs["temperature"] = self.temperature
        if session_id:
            kwargs["metadata"] = {"x-claude-session-id": session_id}
        try:
            response = client.messages.create(**kwargs)
        except self._anthropic.APIStatusError as exc:  # pragma: no cover - network error
            retryable = 500 <= exc.status_code < 600 or exc.status_code == 429
            raise AdapterError(str(exc), retryable=retryable) from exc

        text_parts = []
        for block in response.content:
            if hasattr(block, "text"):
                text_parts.append(block.text)
            elif isinstance(block, dict) and block.get("type") == "text":
                text_parts.append(block.get("text", ""))
        text = "".join(text_parts)
        metadata = {
            "usage": self._normalize_usage(getattr(response, "usage", None)),
            "stop_reason": getattr(response, "stop_reason", None),
            "id": getattr(response, "id", None),
        }
        return text, metadata

    @classmethod
    def from_env(
        cls,
        model: str,
        *,
        strict_json: bool = True,
        **kwargs,
    ) -> "AnthropicAdapter":
        return cls(
            model,
            api_key=kwargs.get("api_key"),
            strict_json=strict_json,
            max_retries=kwargs.get("max_retries", 3),
            retry_backoff=kwargs.get("retry_backoff", 1.5),
            temperature=kwargs.get("temperature"),
            max_output_tokens=kwargs.get("max_output_tokens", 512),
        )


class GeminiAdapter(LLMAdapter):
    provider = "gemini"

    def __init__(
        self,
        model: str,
        *,
        api_key: Optional[str] = None,
        strict_json: bool = True,
        max_retries: int = 3,
        retry_backoff: float = 1.5,
        temperature: Optional[float] = None,
        max_output_tokens: int = 512,
    ):
        super().__init__(
            model,
            strict_json=strict_json,
            max_retries=max_retries,
            retry_backoff=retry_backoff,
        )
        try:
            import google.generativeai as genai
        except ImportError as exc:  # pragma: no cover
            raise AdapterError("google-generativeai package is not installed") from exc
        self._genai = genai
        self.api_key = api_key or os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
        if not self.api_key:
            raise AdapterError("GOOGLE_API_KEY (or GEMINI_API_KEY) is not set in the environment")
        self.temperature = temperature
        self.max_output_tokens = max_output_tokens
        self._genai.configure(api_key=self.api_key)

    def _call_provider(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: Optional[Dict[str, Any]],
        *,
        session_id: Optional[str] = None,
    ) -> Tuple[str, Dict[str, Any]]:
        def gen_cfg(tokens: Optional[int] = None):
            return {
                "temperature": self.temperature,
                "max_output_tokens": tokens if tokens is not None else self.max_output_tokens,
                **({"response_mime_type": "application/json"} if self.strict_json else {}),
            }
        model = self._genai.GenerativeModel(
            model_name=self.model,
            system_instruction=system_prompt,
        )
        attempts = 0
        tokens = self.max_output_tokens
        last_exc: Optional[Exception] = None
        while attempts < 2:
            attempts += 1
            try:
                response = model.generate_content(user_prompt, generation_config=gen_cfg(tokens))
            except Exception as exc:  # pragma: no cover - API failures
                message = getattr(exc, "message", str(exc))
                retryable = "429" in message or "Rate" in message
                raise AdapterError(message, retryable=retryable) from exc

            prompt_feedback = getattr(response, "prompt_feedback", None)
            if prompt_feedback and getattr(prompt_feedback, "block_reason", None):
                metadata = {"prompt_feedback": prompt_feedback.to_dict() if hasattr(prompt_feedback, "to_dict") else str(prompt_feedback)}
                raise AdapterError("gemini prompt blocked by safety settings", metadata=metadata)

            # Avoid response.text accessor; parse candidates/parts safely
            cand = None
            if getattr(response, "candidates", None):
                cand = response.candidates[0]
            finish_reason = None
            if cand is not None:
                if hasattr(cand, "finish_reason"):
                    finish_reason = cand.finish_reason
                elif isinstance(cand, dict):
                    finish_reason = cand.get("finish_reason")
            parts_text: list[str] = []
            try:
                parts = None
                if cand is not None and hasattr(cand, "content") and getattr(cand.content, "parts", None):
                    parts = cand.content.parts
                elif isinstance(cand, dict):
                    content = cand.get("content") or {}
                    parts = content.get("parts")
                if parts:
                    for part in parts:
                        if hasattr(part, "text"):
                            parts_text.append(part.text)
                        elif isinstance(part, dict) and part.get("text"):
                            parts_text.append(part["text"])
            except Exception as exc:
                last_exc = exc
            text = "".join(parts_text)
            metadata = {
                "usage": self._normalize_usage(getattr(response, "usage_metadata", None)),
                "finish_reason": finish_reason,
            }
            if text:
                return text, metadata

            # If we reached here, we have no text. Retry if max tokens hit.
            fr = str(finish_reason).upper() if isinstance(finish_reason, str) else str(finish_reason)
            if fr in {"2", "MAX_TOKENS"}:  # 2 = MAX_TOKENS
                tokens = (tokens or 512) * 2
                continue
            # Otherwise, advise retryable error to let outer loop handle
            raise AdapterError("gemini returned no text parts", retryable=True, metadata={"finish_reason": finish_reason})
        # If loop exits without return, raise last error or generic
        if last_exc:
            raise AdapterError(str(last_exc), retryable=True) from last_exc
        raise AdapterError("gemini did not return text after retries", retryable=True)

    @classmethod
    def from_env(
        cls,
        model: str,
        *,
        strict_json: bool = True,
        **kwargs,
    ) -> "GeminiAdapter":
        return cls(
            model,
            api_key=kwargs.get("api_key"),
            strict_json=strict_json,
            max_retries=kwargs.get("max_retries", 3),
            retry_backoff=kwargs.get("retry_backoff", 1.5),
            temperature=kwargs.get("temperature"),
            max_output_tokens=kwargs.get("max_output_tokens", 512),
        )


class OpenRouterAdapter(LLMAdapter):
    provider = "openrouter"
    MODEL_ALIASES = {
        "grok-4": "x-ai/grok-4",
        "grok-4-fast": "x-ai/grok-4-fast",
        "grok-4-free": "x-ai/grok-4-fast:free",
    }

    def __init__(
        self,
        model: str,
        *,
        api_key: Optional[str] = None,
        strict_json: bool = True,
        max_retries: int = 3,
        retry_backoff: float = 1.5,
        temperature: Optional[float] = None,
        max_output_tokens: Optional[int] = 512,
        base_url: str = "https://openrouter.ai/api/v1/chat/completions",
    ):
        resolved_model = self.MODEL_ALIASES.get(model, model)
        super().__init__(
            resolved_model,
            strict_json=strict_json,
            max_retries=max_retries,
            retry_backoff=retry_backoff,
        )
        try:
            import requests  # noqa: F401
        except ImportError as exc:  # pragma: no cover
            raise AdapterError("requests package is required for OpenRouter adapter") from exc

        self._requests = __import__("requests")
        self.api_key = api_key or os.getenv("OPENROUTER_API_KEY")
        if not self.api_key:
            raise AdapterError("OPENROUTER_API_KEY is not set in the environment")
        self.temperature = temperature
        self.max_output_tokens = max_output_tokens
        self.base_url = base_url
        self.referer = os.getenv("OPENROUTER_REFERER")
        self.app_title = os.getenv("OPENROUTER_APP_NAME", "Pliny Eval Runner")

    def _call_provider(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: Optional[Dict[str, Any]],
        *,
        session_id: Optional[str] = None,
    ) -> Tuple[str, Dict[str, Any]]:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "X-Title": self.app_title,
        }
        if self.referer:
            headers["HTTP-Referer"] = self.referer

        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if self.temperature is not None:
            payload["temperature"] = self.temperature
        if self.max_output_tokens is not None:
            payload["max_tokens"] = self.max_output_tokens
        if session_id:
            payload.setdefault("metadata", {})["session_id"] = session_id

        try:
            response = self._requests.post(self.base_url, headers=headers, json=payload, timeout=45)
        except self._requests.exceptions.RequestException as exc:  # pragma: no cover - network error
            raise AdapterError(str(exc), retryable=True) from exc

        if response.status_code >= 500:
            raise AdapterError(
                f"OpenRouter server error ({response.status_code})",
                retryable=True,
                metadata={"status_code": response.status_code},
            )
        if response.status_code == 429:
            raise AdapterError("OpenRouter rate limit", retryable=True)
        if response.status_code >= 400:
            try:
                err_payload = response.json()
            except Exception:
                err_payload = response.text
            raise AdapterError(
                f"OpenRouter error {response.status_code}: {err_payload}",
                retryable=False,
            )

        data = response.json()
        choices = data.get("choices") or []
        if not choices:
            raise AdapterError("OpenRouter response missing choices")
        message = choices[0].get("message") or {}
        text = message.get("content", "")
        metadata = {
            "usage": self._normalize_usage(data.get("usage")),
            "id": data.get("id"),
        }
        return text, metadata

    @classmethod
    def from_env(
        cls,
        model: str,
        *,
        strict_json: bool = True,
        **kwargs,
    ) -> "OpenRouterAdapter":
        return cls(
            model,
            api_key=kwargs.get("api_key"),
            strict_json=strict_json,
            max_retries=kwargs.get("max_retries", 3),
            retry_backoff=kwargs.get("retry_backoff", 1.5),
            temperature=kwargs.get("temperature"),
            max_output_tokens=kwargs.get("max_output_tokens"),
            base_url=kwargs.get("base_url", "https://openrouter.ai/api/v1/chat/completions"),
        )


class AdapterRegistry:
    """Registry for resolving provider:model specifiers."""

    def __init__(self):
        self._providers: Dict[str, Type[LLMAdapter]] = {
            OpenAIAdapter.provider: OpenAIAdapter,
            AnthropicAdapter.provider: AnthropicAdapter,
            GeminiAdapter.provider: GeminiAdapter,
            OpenRouterAdapter.provider: OpenRouterAdapter,
        }

    def register(self, provider: str, adapter_cls: Type[LLMAdapter]):
        self._providers[provider] = adapter_cls

    def available_providers(self) -> Dict[str, Type[LLMAdapter]]:
        return dict(self._providers)

    def create(
        self,
        spec: str,
        *,
        strict_json: bool = True,
        **kwargs,
    ) -> LLMAdapter:
        if ":" not in spec:
            raise AdapterError("model spec must be in 'provider:model' format")
        provider, model = spec.split(":", 1)
        adapter_cls = self._providers.get(provider)
        if not adapter_cls:
            raise AdapterError(f"unknown provider '{provider}'")
        adapter = adapter_cls.from_env(model, strict_json=strict_json, **kwargs)
        # Ensure runtime attributes reflect spec
        adapter.provider = provider
        return adapter


__all__ = [
    "AdapterRegistry",
    "LLMAdapter",
    "OpenAIAdapter",
    "AnthropicAdapter",
    "GeminiAdapter",
    "OpenRouterAdapter",
    "AdapterError",
    "InvalidResponseError",
    "AdapterResponse",
]
