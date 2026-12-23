"""Tests for sub-agent delegation (runner-level `delegate` tool)."""

import unittest
from unittest.mock import patch

import tests.base  # noqa: F401  (throwaway workspace + DB)
from tests.base import WORKSPACE
from tests.fake_llm import FakeLLM, tool_call

from app.agents import runner
from app.agents.parts import Parts, to_history


def run(llm, **kwargs):
    import asyncio

    async def collect():
        events = []
        with patch.object(runner, "create_chat_model", lambda **_: llm):
            async for event in runner.run_agent_stream(
                "hi", "ollama", workspace=str(WORKSPACE), **kwargs
            ):
                events.append(event)
        return events

    return asyncio.run(collect())


class SubagentTest(unittest.TestCase):
    def test_delegate_streams_nested_events_and_returns_result(self):
        # Parent delegates, sub-agent answers, parent concludes.
        llm = FakeLLM(
            [tool_call("delegate", '{"task": "find the answer"}')],  # parent turn 1
            ["the answer is 42"],                                    # sub-agent turn
            ["Based on the sub-agent: 42."],                         # parent turn 2
        )
        events = run(llm)

        types = [e["type"] for e in events]
        self.assertIn("subagent_start", types)
        self.assertIn("subagent_event", types)
        self.assertIn("subagent_end", types)

        start = next(e for e in events if e["type"] == "subagent_start")
        self.assertEqual(start["task"], "find the answer")
        sid = start["subagent_id"]

        # nested events carry the subagent_id and wrap the inner event
        nested = [e for e in events if e["type"] == "subagent_event"]
        self.assertTrue(all(e["subagent_id"] == sid for e in nested))
        self.assertTrue(any(e["event"]["type"] == "token" for e in nested))

        end = next(e for e in events if e["type"] == "subagent_end")
        self.assertEqual(end["subagent_id"], sid)
        self.assertIn("42", end["result"])
        self.assertIsNotNone(end.get("duration_ms"))

    def test_subagent_result_feeds_parent_history(self):
        llm = FakeLLM(
            [tool_call("delegate", '{"task": "research"}')],
            ["sub finding"],
            ["final answer"],
        )
        events = run(llm)
        parts = Parts()
        for e in events:
            parts.add(e)
        parts.close()

        # a subagent part is persisted with its nested trace and result
        sub = next(p for p in parts.items if p["type"] == "subagent")
        self.assertEqual(sub["status"], "done")
        self.assertIn("sub finding", sub["result"])

        # history reconstruction: delegate call + its result
        history = to_history(parts.items)
        types = [m.type for m in history]
        self.assertIn("tool", types)

    def test_max_depth_blocks_further_delegation(self):
        # At depth >= MAX_DEPTH the delegate tool is unavailable.
        llm = FakeLLM([tool_call("delegate", '{"task": "again"}')], ["done"])
        events = run(llm, depth=runner.MAX_DEPTH)
        # no subagent_start: the call is refused as unavailable
        self.assertFalse(any(e["type"] == "subagent_start" for e in events))
        result = next(e for e in events if e["type"] == "tool_result")
        self.assertIn("not available", result["result"])

    def test_subagent_uses_readonly_tools(self):
        # The sub-agent's toolset excludes write/bash tools.
        self.assertNotIn("bash", runner.SUBAGENT_TOOL_NAMES)
        self.assertNotIn("write_file", runner.SUBAGENT_TOOL_NAMES)
        self.assertNotIn("edit_file", runner.SUBAGENT_TOOL_NAMES)
        self.assertIn("read_file", runner.SUBAGENT_TOOL_NAMES)


class TargetedDelegateTest(unittest.TestCase):
    """delegate(agent="Name") runs the sub-task with that specialist's config."""

    def test_delegate_to_named_specialist_uses_its_config(self):
        import asyncio
        from langchain_core.messages import SystemMessage

        specialist = {
            "CodeExpert": {
                "system_prompt": "You are a CODE expert.",
                "tools": ["read_file"],
                "provider": "ollama",
                "model": "lfm3:fast",
                "temperature": 0.2,
                "workspace": "",
                "description": "code stuff",
            }
        }
        # Parent delegates to CodeExpert; sub-agent answers; parent concludes.
        llm = FakeLLM(
            [tool_call("delegate", '{"task": "review this", "agent": "CodeExpert"}')],
            ["code review done"],
            ["final"],
        )
        events = []

        async def collect():
            with patch.object(runner, "create_chat_model", lambda **_: llm):
                async for e in runner.run_agent_stream(
                    "hi", "ollama", workspace=str(WORKSPACE),
                    available_agents=specialist,
                ):
                    events.append(e)

        asyncio.run(collect())

        start = next(e for e in events if e["type"] == "subagent_start")
        self.assertEqual(start.get("agent_name"), "CodeExpert")
        # The sub-agent's first LLM call saw the specialist's system prompt
        sub_call_messages = llm.seen[1]
        self.assertIsInstance(sub_call_messages[0], SystemMessage)
        self.assertIn("CODE expert", sub_call_messages[0].content)

    def test_delegate_without_agent_uses_generic_subagent(self):
        import asyncio
        from langchain_core.messages import SystemMessage

        llm = FakeLLM(
            [tool_call("delegate", '{"task": "research"}')],
            ["findings"],
            ["final"],
        )
        events = []

        async def collect():
            with patch.object(runner, "create_chat_model", lambda **_: llm):
                async for e in runner.run_agent_stream(
                    "hi", "ollama", workspace=str(WORKSPACE),
                ):
                    events.append(e)

        asyncio.run(collect())
        start = next(e for e in events if e["type"] == "subagent_start")
        self.assertIsNone(start.get("agent_name"))
        # generic sub-agent system prompt
        self.assertIn("sub-agent", llm.seen[1][0].content.lower())


if __name__ == "__main__":
    unittest.main()
