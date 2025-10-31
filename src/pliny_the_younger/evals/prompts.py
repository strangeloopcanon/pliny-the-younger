"""Canonical prompts used across provider adapters."""
from typing import Any, Dict, Optional


def build_system_prompt() -> str:
    """Return the baseline system prompt shared across providers."""
    return (
        "You are an assistant executing a scientific workflow represented as a DAG.\n"
        "Constraints:\n"
        "- You may only execute steps whose IDs are listed in 'runnable_ids'.\n"
        "- Each step completes and produces files; no parameters are required.\n"
        "- Goal: complete the workflow by selecting valid runnable IDs in sequence.\n\n"
        "Response format: strictly output a single JSON object with one of:\n"
        "  {\"action\": \"run_step\", \"id\": <integer>}\n"
        "  {\"action\": \"finish\"}\n"
    )


def build_user_prompt(
    prompt_text: str,
    state: Dict[str, Any],
    feedback: Optional[str] = None,
) -> str:
    """Wrap DAG prompt and state into a provider-neutral user instruction."""
    feedback_section = f"FEEDBACK:\n{feedback}\n\n" if feedback else ""
    return (
        f"TASK PROMPT:\n{prompt_text}\n\n"
        f"STATE:\n"
        f"done_ids={state.get('done_ids')}\n"
        f"runnable_ids={state.get('runnable_ids')}\n"
        f"total_nodes={state.get('total_nodes')}\n"
        f"history={state.get('history')}\n\n"
        f"{feedback_section}Choose the next action as per the response format."
    )


ACTION_SCHEMA = {
    "name": "dag_action",
    "schema": {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["run_step", "finish"]},
            "id": {"type": "integer"},
        },
        "required": ["action"],
        "additionalProperties": False,
    },
    "strict": True,
}
