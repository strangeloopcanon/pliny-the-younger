"""Evaluation runner orchestrating env rollouts against LLM adapters."""
from __future__ import annotations

import json
import os
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

from env.galaxy_env import GalaxyDAGEnv

from .adapters import AdapterError, AdapterResponse, InvalidResponseError, LLMAdapter
from .prompts import ACTION_SCHEMA, build_system_prompt, build_user_prompt


@dataclass
class EvaluationConfig:
    dag_path: str
    model_spec: str
    max_steps: int = 30
    strict_json: bool = True
    max_invalid_responses: int = 3
    output_root: str = os.path.join("runs", "evals")
    suite_name: Optional[str] = None
    session_prefix: Optional[str] = None


@dataclass
class TranscriptEvent:
    role: str
    payload: Dict[str, Any]
    timestamp: float = field(default_factory=time.time)


@dataclass
class EvaluationResult:
    success: bool
    dag_path: str
    model_spec: str
    provider: str
    model: str
    steps_executed: List[int]
    invalid_responses: int
    total_reward: int
    elapsed_seconds: float
    output_trace: str
    transcript: List[TranscriptEvent]
    errors: List[str]

    def to_json(self) -> Dict[str, Any]:
        data = asdict(self)
        data["transcript"] = [asdict(event) for event in self.transcript]
        return data


class EvaluationRunner:
    """Coordinates DAG rollouts with a single adapter."""

    def __init__(self, adapter: LLMAdapter, config: EvaluationConfig):
        self.adapter = adapter
        self.config = config

    def run(self) -> EvaluationResult:
        env = GalaxyDAGEnv(self.config.dag_path)
        env.reset()
        prompt_text = env.prompt()
        system_prompt = build_system_prompt()
        transcript: List[TranscriptEvent] = []
        transcript.append(
            TranscriptEvent(
                role="system",
                payload={
                    "prompt": system_prompt,
                    "dag_prompt": prompt_text,
                },
            )
        )

        invalid_responses = 0
        total_reward = 0
        feedback: Optional[str] = None
        start = time.time()
        session_id = self._build_session_id()
        errors: List[str] = []

        for _ in range(self.config.max_steps):
            state = env.state()
            if not state.get("runnable_ids"):
                break
            user_prompt = build_user_prompt(prompt_text, state, feedback)
            transcript.append(TranscriptEvent(role="user", payload={"prompt": user_prompt}))
            feedback = None

            try:
                response = self.adapter.generate_action(
                    system_prompt,
                    user_prompt,
                    schema=ACTION_SCHEMA,
                    session_id=session_id,
                )
            except InvalidResponseError as exc:
                invalid_responses += 1
                transcript.append(
                    TranscriptEvent(
                        role="adapter",
                        payload={
                            "error": str(exc),
                            "metadata": exc.metadata,
                        },
                    )
                )
                if invalid_responses >= self.config.max_invalid_responses:
                    errors.append("max invalid responses reached")
                    break
                feedback = "Your last message was not valid JSON. Reply with a single JSON object that matches the schema."
                continue
            except AdapterError as exc:
                errors.append(str(exc))
                transcript.append(
                    TranscriptEvent(
                        role="adapter",
                        payload={
                            "error": str(exc),
                            "metadata": exc.metadata,
                        },
                    )
                )
                break

            transcript.append(
                TranscriptEvent(
                    role="model",
                    payload={
                        "raw_text": response.raw_text,
                        "decision": response.decision,
                        "metadata": response.metadata,
                    },
                )
            )

            decision = response.decision
            if decision["action"] == "finish":
                break

            step_result = env.step(decision["id"])
            if not step_result.get("ok"):
                invalid_responses += 1
                errors.append(step_result.get("error", "environment rejected action"))
                transcript.append(
                    TranscriptEvent(
                        role="env",
                        payload={"error": step_result},
                    )
                )
                feedback = (
                    "That action was invalid because the node was not runnable. "
                    "Reply with a JSON command that selects from the runnable_ids list."
                )
                if invalid_responses >= self.config.max_invalid_responses:
                    errors.append("max invalid responses reached")
                    break
                continue

            total_reward += int(step_result.get("reward", 0))
            transcript.append(
                TranscriptEvent(
                    role="env",
                    payload={
                        "result": step_result,
                        "state": env.state(),
                    },
                )
            )

        elapsed = time.time() - start
        success = env.complete()
        output_trace = self._write_result(env, total_reward, invalid_responses, elapsed, transcript, errors, success)
        return EvaluationResult(
            success=success,
            dag_path=self.config.dag_path,
            model_spec=self.config.model_spec,
            provider=self.adapter.provider,
            model=self.adapter.model,
            steps_executed=list(env.history),
            invalid_responses=invalid_responses,
            total_reward=total_reward,
            elapsed_seconds=elapsed,
            output_trace=output_trace,
            transcript=transcript,
            errors=errors,
        )

    # Helpers ------------------------------------------------------------
    def _build_session_id(self) -> Optional[str]:
        if not self.config.session_prefix:
            return None
        base = os.path.splitext(os.path.basename(self.config.dag_path))[0]
        return f"{self.config.session_prefix}-{base}-{int(time.time())}"

    def _write_result(
        self,
        env: GalaxyDAGEnv,
        reward: int,
        invalid_responses: int,
        elapsed: float,
        transcript: List[TranscriptEvent],
        errors: List[str],
        success: bool,
    ) -> str:
        suite = self.config.suite_name or "ad-hoc"
        dag_base = os.path.splitext(os.path.basename(self.config.dag_path))[0]
        model_safe = self.adapter.model.replace(":", "_").replace("/", "-")
        provider_root = os.path.join(self.config.output_root, suite, self.adapter.provider, model_safe)
        os.makedirs(provider_root, exist_ok=True)
        ts = time.strftime("%Y%m%d_%H%M%S")
        result_path = os.path.join(provider_root, f"{dag_base}__{ts}.json")
        payload = {
            "dag": self.config.dag_path,
            "run_dir": env.run_dir,
            "model_spec": self.config.model_spec,
            "provider": self.adapter.provider,
            "model": self.adapter.model,
            "success": success,
            "steps": list(env.history),
            "total_reward": reward,
            "invalid_responses": invalid_responses,
            "elapsed_seconds": elapsed,
            "errors": errors,
            "transcript": [asdict(event) for event in transcript],
        }
        with open(result_path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2)
        return result_path


__all__ = [
    "EvaluationRunner",
    "EvaluationConfig",
    "EvaluationResult",
]
