"""Context window management: detection, token estimation, history truncation.

Goals:
- Detect the effective context window of a model (override > Modelfile > 4096).
- Estimate tokens (~4 chars/token) before calls, read real usage after.
- Fit message history into a token budget by whole turns, never separating a
  tool call from its result.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from typing import Any

from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    ToolMessage,
)

CHARS_PER_TOKEN = 4
DEFAULT_CONTEXT_WINDOW = 4096
RESERVE_RATIO = 0.25  # share of the window reserved for the model's response
TOOL_RESULT_PREVIEW = 500  # chars kept when shortening old tool results


# ---------------------------------------------------------------------------
# Token estimation
# ---------------------------------------------------------------------------

def estimate_tokens(text: str) -> int:
    """Rough token estimate: ~4 characters per token."""
    if not text:
        return 0
    return max(1, len(text) // CHARS_PER_TOKEN)


def message_tokens(msg: BaseMessage) -> int:
    """Estimated tokens of a single message, including tool call args."""
    total = estimate_tokens(msg.content or "")
    if isinstance(msg, AIMessage) and msg.tool_calls:
        for tc in msg.tool_calls:
            total += estimate_tokens(json.dumps(tc.get("args", {}), default=str))
    return total


def messages_tokens(messages: list[BaseMessage]) -> int:
    return sum(message_tokens(m) for m in messages)


# ---------------------------------------------------------------------------
# Context window detection
# ---------------------------------------------------------------------------

@lru_cache(maxsize=128)
def _fetch_ollama_num_ctx(base_url: str, model: str) -> int | None:
    """Read num_ctx from the model's Modelfile via Ollama POST /api/show."""
    import httpx

    try:
        resp = httpx.post(
            f"{base_url.rstrip('/')}/api/show",
            json={"name": model},
            timeout=10.0,
        )
        if resp.status_code != 200:
            return None
        data = resp.json()
        for field in ("modelfile", "parameters"):
            text = data.get(field) or ""
            m = re.search(r"num_ctx\s+(\d+)", text)
            if m:
                return int(m.group(1))
    except Exception:
        pass
    return None


def get_context_window(
    provider: str,
    model: str,
    base_url: str = "http://localhost:11434",
    override: int | None = None,
) -> int:
    """Effective context window: override > Modelfile num_ctx > 4096."""
    if override:
        return override
    if provider == "ollama" and model:
        detected = _fetch_ollama_num_ctx(base_url, model)
        if detected:
            return detected
    return DEFAULT_CONTEXT_WINDOW


def compute_budget(
    window: int,
    system_prompt: str = "",
    tool_schemas_tokens: int = 0,
) -> int:
    """Token budget available for the conversation history.

    budget = window - response reserve (25%) - system prompt - tool schemas.
    """
    reserve = int(window * RESERVE_RATIO)
    system_tokens = estimate_tokens(system_prompt)
    budget = window - reserve - system_tokens - tool_schemas_tokens
    return max(budget, 256)  # never go below a minimal viable budget


def estimate_tool_schemas_tokens(tools: list[Any]) -> int:
    """Estimated tokens of the tool schemas bound to the model."""
    total = 0
    for t in tools:
        total += estimate_tokens(getattr(t, "name", "") or "")
        total += estimate_tokens(getattr(t, "description", "") or "")
        schema = getattr(t, "args_schema", None)
        if schema:
            try:
                if isinstance(schema, dict):
                    total += estimate_tokens(json.dumps(schema, default=str))
                elif hasattr(schema, "model_json_schema"):
                    total += estimate_tokens(json.dumps(schema.model_json_schema(), default=str))
            except Exception:
                pass
    return total


# ---------------------------------------------------------------------------
# History truncation
# ---------------------------------------------------------------------------

def _group_turns(messages: list[BaseMessage]) -> list[list[BaseMessage]]:
    """Group messages into turns.

    A turn starts at each HumanMessage and includes every following message
    until the next HumanMessage. Tool call/result pairs therefore always stay
    in the same turn and are never separated. Leading non-human messages
    (e.g. a SystemMessage) form their own leading group.
    """
    turns: list[list[BaseMessage]] = []
    current: list[BaseMessage] = []
    for msg in messages:
        if isinstance(msg, HumanMessage) and current:
            turns.append(current)
            current = []
        current.append(msg)
    if current:
        turns.append(current)
    return turns


def _shorten_tool_results(turns: list[list[BaseMessage]], skip_last_turn: bool) -> int:
    """Truncate old ToolMessage contents in place. Returns count shortened."""
    shortened = 0
    process = turns[:-1] if (skip_last_turn and len(turns) > 1) else turns
    for turn in process:
        for i, msg in enumerate(turn):
            if isinstance(msg, ToolMessage) and len(msg.content or "") > TOOL_RESULT_PREVIEW:
                original_len = len(msg.content)
                turn[i] = ToolMessage(
                    content=(
                        msg.content[:TOOL_RESULT_PREVIEW]
                        + f"\n… [résultat tronqué : {original_len} caractères au total]"
                    ),
                    tool_call_id=msg.tool_call_id,
                )
                shortened += 1
    return shortened


def fit_messages_to_budget(
    messages: list[BaseMessage], budget_tokens: int
) -> tuple[list[BaseMessage], dict[str, Any]]:
    """Fit a message list into a token budget.

    Strategy:
    1. If everything fits, return unchanged.
    2. Shorten old tool results (all turns except the most recent).
    3. Drop oldest whole turns until it fits. The most recent turn is never
       dropped, and tool call/result pairs stay together (same turn).
    4. If the most recent turn alone still exceeds the budget, shorten its
       tool results too; if it still does not fit, flag `oversized`.

    Returns (fitted_messages, stats). stats keys:
      tokens_before, tokens_after, budget, dropped_turns, shortened_tools,
      oversized (bool)
    """
    stats: dict[str, Any] = {
        "tokens_before": messages_tokens(messages),
        "tokens_after": 0,
        "budget": budget_tokens,
        "dropped_turns": 0,
        "shortened_tools": 0,
        "oversized": False,
    }

    if stats["tokens_before"] <= budget_tokens:
        stats["tokens_after"] = stats["tokens_before"]
        return list(messages), stats

    turns = _group_turns(messages)

    # Step 2: shorten old tool results (keep the most recent turn intact)
    stats["shortened_tools"] += _shorten_tool_results(turns, skip_last_turn=True)

    # Step 3: drop oldest whole turns, never the most recent one
    while len(turns) > 1:
        total = sum(message_tokens(m) for t in turns for m in t)
        if total <= budget_tokens:
            break
        turns.pop(0)
        stats["dropped_turns"] += 1

    # Step 4: last turn alone still too big -> shorten its tool results too
    total = sum(message_tokens(m) for t in turns for m in t)
    if total > budget_tokens and turns:
        stats["shortened_tools"] += _shorten_tool_results(turns, skip_last_turn=False)
        total = sum(message_tokens(m) for t in turns for m in t)

    fitted = [m for t in turns for m in t]
    stats["tokens_after"] = messages_tokens(fitted)
    if stats["tokens_after"] > budget_tokens:
        stats["oversized"] = True

    return fitted, stats
