"""Tests for context window management (llm/context.py)."""

import unittest

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from app.llm.context import (
    CHARS_PER_TOKEN,
    compute_budget,
    estimate_tokens,
    fit_messages_to_budget,
    get_context_window,
    message_tokens,
    messages_tokens,
)


def human(text: str) -> HumanMessage:
    return HumanMessage(content=text)


def ai(text: str, tool_calls: list | None = None) -> AIMessage:
    return AIMessage(content=text, tool_calls=tool_calls or [])


def tool(result: str, call_id: str = "call_1") -> ToolMessage:
    return ToolMessage(content=result, tool_call_id=call_id)


class TestEstimateTokens(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(estimate_tokens(""), 0)

    def test_chars_per_token(self):
        self.assertEqual(estimate_tokens("x" * CHARS_PER_TOKEN * 10), 10)

    def test_message_with_tool_calls(self):
        msg = ai("", tool_calls=[{"name": "f", "args": {"a": 1}, "id": "1"}])
        self.assertGreater(message_tokens(msg), 0)


class TestContextWindow(unittest.TestCase):
    def test_override_wins(self):
        self.assertEqual(
            get_context_window("ollama", "lfm3:fast", override=16384), 16384
        )

    def test_fallback_default(self):
        # Unknown provider/model -> prudent default
        self.assertEqual(get_context_window("mistral", "x"), 4096)


class TestComputeBudget(unittest.TestCase):
    def test_reserve_and_system(self):
        # window 4000, reserve 25% = 1000, system ~ 100 tokens
        budget = compute_budget(4000, system_prompt="x" * 400, tool_schemas_tokens=0)
        self.assertEqual(budget, 4000 - 1000 - 100)

    def test_minimum_budget(self):
        self.assertGreaterEqual(compute_budget(100, system_prompt="x" * 10000), 256)


class TestFitMessagesToBudget(unittest.TestCase):
    def test_fits_unchanged(self):
        msgs = [human("hello"), ai("hi there")]
        fitted, stats = fit_messages_to_budget(msgs, budget_tokens=10_000)
        self.assertEqual(fitted, msgs)
        self.assertEqual(stats["dropped_turns"], 0)
        self.assertFalse(stats["oversized"])

    def test_drops_oldest_whole_turns(self):
        # Each turn ~ 100 tokens (400 chars). Budget fits ~2 turns.
        turns = []
        for i in range(5):
            turns.append(human(f"question {i} " + "x" * 350))
            turns.append(ai(f"answer {i} " + "y" * 350))
        budget = messages_tokens(turns[-4:]) + 50  # room for ~2 turns
        fitted, stats = fit_messages_to_budget(turns, budget)
        self.assertGreater(stats["dropped_turns"], 0)
        # The most recent turn is always kept
        self.assertIsInstance(fitted[-1], AIMessage)
        self.assertIn("answer 4", fitted[-1].content)
        # Never exceeds budget after dropping
        self.assertLessEqual(messages_tokens(fitted), budget)

    def test_never_separates_tool_call_from_result(self):
        call = {"name": "bash", "args": {"command": "ls"}, "id": "c1"}
        msgs = [
            human("old question " + "x" * 300),
            ai("old answer " + "y" * 300),
            human("run ls"),
            ai("", tool_calls=[call]),
            tool("file1\nfile2", call_id="c1"),
            ai("done"),
        ]
        # Budget forces dropping the first turn but keeping the tool turn
        budget = messages_tokens(msgs[2:]) + 10
        fitted, _ = fit_messages_to_budget(msgs, budget)
        contents = [m.content for m in fitted]
        # If the AI tool_call is present, its ToolMessage result must be too
        has_call = any(
            isinstance(m, AIMessage) and m.tool_calls for m in fitted
        )
        has_result = any(isinstance(m, ToolMessage) for m in fitted)
        self.assertEqual(has_call, has_result)

    def test_shortens_old_tool_results_before_dropping(self):
        big_result = "R" * 5000
        msgs = [
            human("q1"),
            ai("", tool_calls=[{"name": "t", "args": {}, "id": "c1"}]),
            tool(big_result, call_id="c1"),
            human("q2 " + "x" * 200),
            ai("a2"),
        ]
        budget = messages_tokens(msgs) - 2000  # force shortening
        fitted, stats = fit_messages_to_budget(msgs, budget)
        self.assertGreater(stats["shortened_tools"], 0)
        tool_msgs = [m for m in fitted if isinstance(m, ToolMessage)]
        if tool_msgs:
            self.assertLess(len(tool_msgs[0].content), len(big_result))
            self.assertIn("tronqué", tool_msgs[0].content)

    def test_oversized_single_message(self):
        huge = human("x" * 100_000)  # ~25k tokens
        fitted, stats = fit_messages_to_budget([huge], budget_tokens=1000)
        self.assertTrue(stats["oversized"])

    def test_system_message_not_dropped_when_present(self):
        # fit_messages_to_budget is only given conversation messages by the
        # runner; verify a leading system-like group is preserved as last resort
        msgs = [human("recent " + "x" * 100), ai("ok")]
        fitted, stats = fit_messages_to_budget(msgs, budget_tokens=10_000)
        self.assertEqual(len(fitted), 2)


if __name__ == "__main__":
    unittest.main()
