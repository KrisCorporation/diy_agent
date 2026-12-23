"""A scripted chat model: one list of chunks per call."""

from langchain_core.messages import AIMessageChunk


class FakeLLM:
    def __init__(self, *turns):
        self.turns = list(turns)
        self.seen: list[list] = []

    def bind_tools(self, tools):
        return self

    async def astream(self, messages):
        self.seen.append(list(messages))
        for chunk in self.turns.pop(0):
            yield AIMessageChunk(content=chunk) if isinstance(chunk, str) else chunk


def tool_call(name: str, args: str, call_id: str = "call00001") -> AIMessageChunk:
    return AIMessageChunk(
        content="",
        tool_call_chunks=[{"name": name, "args": args, "id": call_id, "index": 0}],
    )
