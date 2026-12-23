"""Ordered message parts: built from agent events, replayed as LLM history."""

from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, ToolMessage

# Max characters of a tool result stored in the database
MAX_STORED_RESULT = 2000


class Parts:
    """Chronological trace of one assistant turn."""

    def __init__(self) -> None:
        self.items: list[dict[str, Any]] = []
        self.tool_calls: list[dict] = []

    def add(self, event: dict[str, Any]) -> None:
        kind = event["type"]
        if kind in ("token", "reasoning"):
            self._append("text" if kind == "token" else "reasoning", event["content"])
        elif kind == "sources":
            self.items.append({"type": "sources", "documents": event["documents"]})
        elif kind == "tool_call":
            self.tool_calls.append({"name": event["name"], "args": event["args"]})
            self.items.append({
                "type": "tool",
                "name": event["name"],
                "args": event["args"],
                "id": event["id"],
                "status": "running",
            })
        elif kind == "approval_request":
            update: dict[str, Any] = {
                "status": "awaiting_approval",
                "approval_id": event["approval_id"],
            }
            if event.get("diff"):
                update["diff"] = event["diff"]
            self._tool(event["id"]).update(update)
        elif kind == "tool_result":
            self._tool(event["id"]).update(
                status="denied" if event["denied"] else "done",
                result=event["result"][:MAX_STORED_RESULT],
            )
        elif kind == "subagent_start":
            self.items.append({
                "type": "subagent",
                "id": event["subagent_id"],
                "call_id": event.get("id"),
                "task": event.get("task", ""),
                "agent_name": event.get("agent_name"),
                "status": "running",
                "parts": [],
            })
        elif kind == "subagent_event":
            sub = self._subagent(event["subagent_id"])
            if sub is not None:
                self._add_nested(sub["parts"], event["event"])
        elif kind == "subagent_end":
            sub = self._subagent(event["subagent_id"])
            if sub is not None:
                sub["status"] = "done"
                sub["result"] = event["result"][:MAX_STORED_RESULT]
                if event.get("duration_ms") is not None:
                    sub["duration_ms"] = event["duration_ms"]

    def _subagent(self, subagent_id: str) -> dict | None:
        for p in reversed(self.items):
            if p["type"] == "subagent" and p["id"] == subagent_id:
                return p
        return None

    def _add_nested(self, items: list[dict], event: dict) -> None:
        """Apply a sub-agent event to a nested parts list (recursive trace)."""
        kind = event["type"]
        if kind in ("token", "reasoning"):
            text_kind = "text" if kind == "token" else "reasoning"
            if items and items[-1]["type"] == text_kind:
                items[-1]["content"] += event["content"]
            else:
                items.append({"type": text_kind, "content": event["content"]})
        elif kind == "tool_call":
            items.append({
                "type": "tool",
                "name": event["name"],
                "args": event["args"],
                "id": event["id"],
                "status": "running",
            })
        elif kind == "tool_result":
            for p in reversed(items):
                if p["type"] == "tool" and p.get("id") == event["id"]:
                    p.update(
                        status="denied" if event.get("denied") else "done",
                        result=event["result"][:MAX_STORED_RESULT],
                    )
                    break
        # usage / approval_request inside a sub-agent are not persisted

    def close(self) -> None:
        """Mark the tools that never finished (stop, disconnect, error)."""
        for p in self.items:
            if p["type"] == "tool" and p["status"] in ("running", "awaiting_approval"):
                p.update(status="denied", result="Interrupted")
            elif p["type"] == "subagent" and p["status"] == "running":
                p["status"] = "done"
                p["result"] = p.get("result") or "Interrupted"

    def text(self, kind: str = "text") -> str:
        return "".join(p["content"] for p in self.items if p["type"] == kind)

    def _append(self, kind: str, content: str) -> None:
        if self.items and self.items[-1]["type"] == kind:
            self.items[-1]["content"] += content
        else:
            self.items.append({"type": kind, "content": content})

    def _tool(self, call_id: str) -> dict:
        for p in reversed(self.items):
            if p["type"] == "tool" and p["id"] == call_id:
                return p
        return {}


def to_history(parts: list[dict]) -> list[BaseMessage]:
    """Rebuild the LLM messages of a stored turn, tool calls included."""
    messages: list[BaseMessage] = []
    text = ""
    calls: list[dict] = []

    def flush() -> None:
        nonlocal text, calls
        if not calls:
            return
        messages.append(AIMessage(
            content=text,
            tool_calls=[
                {"name": c["name"], "args": c["args"], "id": c["id"]} for c in calls
            ],
        ))
        messages.extend(
            ToolMessage(content=c.get("result", ""), tool_call_id=c["id"])
            for c in calls
        )
        text, calls = "", []

    for p in parts:
        if p["type"] == "tool" and p.get("id"):
            calls.append(p)
        elif p["type"] == "subagent":
            # A sub-agent run reconstructs as the parent's delegate tool call
            # followed by the sub-agent's result.
            calls.append({
                "name": "delegate",
                "args": {
                    "task": p.get("task", ""),
                    **({"agent": p["agent_name"]} if p.get("agent_name") else {}),
                },
                "id": p.get("call_id") or p.get("id"),
                "result": p.get("result", ""),
            })
        elif p["type"] == "text":
            flush()
            text += p["content"]
        elif p["type"] == "reasoning":
            flush()

    flush()
    if text:
        messages.append(AIMessage(content=text))
    return messages
