import asyncio
import unittest
from unittest.mock import patch

from tests.base import WORKSPACE

from app.agents import runner
from app.agents.parts import Parts, to_history
from app.agents.think import ThinkSplitter
from tests.fake_llm import FakeLLM, tool_call


def split(*chunks):
    splitter = ThinkSplitter()
    pieces = [p for c in chunks for p in splitter.feed(c)] + splitter.flush()
    return tuple(
        "".join(text for kind, text in pieces if kind == wanted)
        for wanted in ("reasoning", "token")
    )


class ThinkTest(unittest.TestCase):
    def test_any_chunking(self):
        text = "a<think>why</think>b < c"
        for size in (1, 2, 3, 7, len(text)):
            with self.subTest(size=size):
                chunks = [text[i:i + size] for i in range(0, len(text), size)]
                self.assertEqual(split(*chunks), ("why", "ab < c"))


def run(llm, **kwargs):
    async def collect():
        with patch.object(runner, "create_chat_model", lambda **_: llm):
            parts = Parts()
            async for event in runner.run_agent_stream(
                "hi", "ollama", workspace=str(WORKSPACE), **kwargs
            ):
                parts.add(event)
            return parts

    return asyncio.run(collect())


class RunnerTest(unittest.TestCase):
    def test_tool_loop_and_history(self):
        llm = FakeLLM([tool_call("calculate", '{"expression": "6*7"}')], ["It is 42"])
        parts = run(llm)
        self.assertEqual(parts.items[0]["result"], "42")
        self.assertEqual(parts.text(), "It is 42")
        history = to_history(parts.items)
        self.assertEqual([m.type for m in history], ["ai", "tool", "ai"])
        self.assertEqual(history[1].content, "42")

    def test_disabled_tool_is_not_executed(self):
        llm = FakeLLM([tool_call("calculate", '{"expression": "1"}')], ["done"])
        parts = run(llm, tool_names=[])
        self.assertIn("not available", parts.items[0]["result"])


if __name__ == "__main__":
    unittest.main()
