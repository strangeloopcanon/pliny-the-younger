# LLM Eval Setup
## Goals
The evaluation harness should exercise the existing DAG play environment against multiple foundation models with identical prompts and scoring.
We want a repeatable flow that can sweep DAGs, capture per step rewards, and emit comparable metrics across vendors.
## Current Capabilities
The repo already ships `scripts/test_llm_env.py` which drives `env.client.EnvClient` with OpenAI Responses API calls.
The JSON RPC server in `scripts/mcp_server.py` exposes everything we need to orchestrate DAG rollouts.
Run artifacts land under `traces/` and `runs/`, but they are not yet normalized for eval reporting.
## Target Workflow
Add a dedicated evaluation package under `src/pliny_the_younger/evals/` with a runner module that picks DAGs, feeds prompts, and records results.
The runner should accept a YAML or JSON suite definition listing DAG paths, min node counts, max steps, and which models to execute.
Each run should emit a structured result file under `runs/evals/<suite>/<timestamp>.json` with summary metrics and the raw step history.
Expose a thin CLI at `scripts/run_model_eval.py` so teams can trigger sweeps from the shell or CI.
## Model Provider Adapters
Centralize provider specific logic in small adapter classes that conform to a `generate_action(system_prompt: str, user_prompt: str, schema: Optional[dict]) -> dict` signature.
Each adapter should expose a `model_id` field and a `from_env()` constructor that reads API keys and optional endpoint overrides.
Map adapters behind short names inside a registry so the runner can resolve `openai:gpt-5`, `anthropic:claude-3-5-sonnet`, or `gemini:gemini-1.5-flash` at runtime.
### OpenAI
Reuse the existing `OpenAI().responses.create` flow and keep the strict JSON response format toggle for parity with `scripts/test_llm_env.py`.
Provide backoff aware retry handling for rate limits and `JSONDecodeError`, ending runs early if the client repeatedly returns invalid payloads.
Allow configuration of `response_format` parameters to future proof for tool calling or JSON schema enforcement.
### Gemini
Use the `google.generativeai` client from the Gemini Text Generation guide, instantiating `GenerativeModel(model)` and calling `generate_content` with the system and user messages joined via the `contents` array.
Authenticate with `GOOGLE_API_KEY` or `GEMINI_API_KEY`, and document the optional `vertex` configuration if teams later need enterprise tenancy.
Handle the `SafetySetting` and candidate block reasons by mapping them to retriable versus terminal errors, and log the safety categories in the eval artifact.
### Anthropic
Adopt the Messages API via `anthropic.Anthropic().messages.create`, composing `system`, `messages`, and `max_output_tokens` per the Claude 3.5 Sonnet guidance.
Respect the `x-claude-session-id` recommendation for traceability by allowing the runner to set a stable session identifier per DAG evaluation.
Capture `stop_reason` values so we can flag truncations separately from successfully emitted JSON actions.
Add friendly aliases so human facing IDs like `claude-4-sonnet` resolve to the latest API id (`claude-sonnet-4-20250514`).
### OpenRouter (Grok, etc.)
Call the OpenRouter Chat Completions endpoint with bearer auth (`OPENROUTER_API_KEY`) and optional headers (`OPENROUTER_REFERER`, `OPENROUTER_APP_NAME`) to satisfy their usage policy.
Reuse the same system/user prompt strategy and parse `choices[0].message.content`; treat 429 and 5xx responses as retryable AdapterErrors so large sweeps can gracefully back off.
## Prompt Strategy
Keep the current system prompt from `scripts/test_llm_env.py` as the canonical set of rules for all providers.
Wrap the DAG state payload in a provider neutral user message and include guidance that the model must respond with strict JSON.
When a model returns invalid JSON, append a short reprimand note to the next user turn instead of mutating the system instructions, so comparisons remain fair.
## Metrics And Logging
Record per step reward, cumulative reward, invalid action count, elapsed runtime, token usage, and any provider specific diagnostics such as safety blocks or rate limits.
Aggregate metrics at the suite level into a CSV or Parquet file under `runs/evals/summary/` so we can trend performance over time.
Emit lightweight Markdown reports inside `docs/eval-reports/` containing model versus reward tables and key observations after each major sweep.
## Configuration And Secrets
Add `.env.example` entries for `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, and `GOOGLE_API_KEY`, and teach the runner to load them via `dotenv` if present.
Expose CLI flags to override max steps, strict JSON enforcement, retry limits, and output root to simplify experimentation.
Document in `README.md` that running Gemini requires `pip install google-generativeai`, Anthropic requires `pip install anthropic`, and OpenAI requires `pip install openai`.
## Testing Strategy
Create provider stub adapters under `tests/pliny_the_younger/evals/fixtures/` that simulate deterministic JSON responses so we can unit test the runner without real API calls.
Add regression tests that replay stored conversation transcripts to confirm we parse rewards and handle invalid JSON repair loops consistently.
Include a smoke test that runs the runner in `--mock` mode against a tiny DAG to ensure the CLI wiring and file outputs remain healthy.
## Rollout Steps
Stage one should factor the existing OpenAI loop into a reusable adapter and establish the result serialization, keeping feature parity with the current script.
Stage two should add Gemini and Anthropic adapters along with provider specific configuration docs and a consolidated Makefile target such as `make evals`.
Stage three should layer on summary reporting, standardized logging, and automated nightly sweeps once the adapters prove stable.
