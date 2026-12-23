"""Tests for edit_file and the approval diff preview (chantier 3)."""

import unittest
from pathlib import Path

import tests.base  # noqa: F401  (throwaway workspace + DB, env set first)
from tests.base import WORKSPACE

from app.tools.preview import fingerprint, preview_call, verify_unchanged
from app.tools.registry import execute_tool
from app.tools.workspace import set_workspace


def write(name: str, content: str) -> Path:
    path = WORKSPACE / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    return path


class EditFileToolTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        set_workspace(str(WORKSPACE))

    async def test_replaces_exactly_one_occurrence(self):
        write("a.txt", "hello world\nhello world\n")
        # two occurrences -> refused
        result = await execute_tool("edit_file", {
            "path": "a.txt", "old_text": "hello", "new_text": "hi"
        })
        self.assertIn("2 times", result)
        # file untouched
        self.assertEqual((WORKSPACE / "a.txt").read_text(), "hello world\nhello world\n")

    async def test_old_text_absent(self):
        write("b.txt", "some content")
        result = await execute_tool("edit_file", {
            "path": "b.txt", "old_text": "nope", "new_text": "x"
        })
        self.assertIn("not found", result)
        self.assertEqual((WORKSPACE / "b.txt").read_text(), "some content")

    async def test_success(self):
        write("c.txt", "foo bar baz")
        result = await execute_tool("edit_file", {
            "path": "c.txt", "old_text": "bar", "new_text": "qux"
        })
        self.assertIn("Edited", result)
        self.assertEqual((WORKSPACE / "c.txt").read_text(), "foo qux baz")

    async def test_escape_workspace_blocked(self):
        result = await execute_tool("edit_file", {
            "path": "../outside.txt", "old_text": "a", "new_text": "b"
        })
        self.assertIn("Blocked", result)

    async def test_not_a_file(self):
        result = await execute_tool("edit_file", {
            "path": "missing.txt", "old_text": "a", "new_text": "b"
        })
        self.assertIn("not a file", result)


class PreviewTest(unittest.TestCase):
    def setUp(self):
        set_workspace(str(WORKSPACE))

    def test_edit_diff_and_fingerprint(self):
        path = write("p.txt", "line1\nline2\nline3\n")
        preview = preview_call("edit_file", {
            "path": "p.txt", "old_text": "line2", "new_text": "LINE2"
        })
        self.assertIsNone(preview["error"])
        self.assertIn("-line2", preview["diff"])
        self.assertIn("+LINE2", preview["diff"])
        self.assertEqual(preview["fingerprint"], fingerprint(path))

    def test_edit_preview_error_when_absent(self):
        write("p2.txt", "content")
        preview = preview_call("edit_file", {
            "path": "p2.txt", "old_text": "zzz", "new_text": "x"
        })
        self.assertIn("not found", preview["error"])

    def test_edit_preview_error_when_duplicate(self):
        write("p3.txt", "dup dup")
        preview = preview_call("edit_file", {
            "path": "p3.txt", "old_text": "dup", "new_text": "x"
        })
        self.assertIn("2 times", preview["error"])

    def test_write_preview_new_file(self):
        preview = preview_call("write_file", {"path": "new.txt", "content": "hello"})
        self.assertIsNone(preview["error"])
        self.assertIn("+hello", preview["diff"])
        self.assertIsNone(preview["fingerprint"])  # file did not exist

    def test_non_file_tool_returns_none(self):
        self.assertIsNone(preview_call("bash", {"command": "ls"}))
        self.assertIsNone(preview_call("calculate", {"expression": "1"}))

    def test_verify_unchanged_detects_modification(self):
        path = write("v.txt", "original")
        fp = fingerprint(path)
        self.assertTrue(verify_unchanged("edit_file", {"path": "v.txt"}, fp))
        # File modified between preview and approval
        path.write_text("changed")
        self.assertFalse(verify_unchanged("edit_file", {"path": "v.txt"}, fp))

    def test_verify_unchanged_new_file_created_in_between(self):
        # write_file preview on a non-existent file: fingerprint None
        self.assertTrue(verify_unchanged("write_file", {"path": "ghost.txt"}, None))
        write("ghost.txt", "someone else")
        self.assertFalse(verify_unchanged("write_file", {"path": "ghost.txt"}, None))

    def test_verify_ignores_non_file_tools(self):
        self.assertTrue(verify_unchanged("bash", {"command": "ls"}, "anything"))


class RunnerDiffTest(unittest.IsolatedAsyncioTestCase):
    """The runner attaches the diff to approval_request and enforces TOCTOU."""

    def setUp(self):
        set_workspace(str(WORKSPACE))

    async def _run(self, llm, approve):
        from unittest.mock import patch
        from app.agents import runner
        from tests.fake_llm import FakeLLM  # noqa: F401

        events = []
        with patch.object(runner, "create_chat_model", lambda **_: llm), \
             patch.object(runner, "wait_for_approval", side_effect=approve):
            async for event in runner.run_agent_stream(
                "edit", "ollama", workspace=str(WORKSPACE), tool_names=["edit_file"]
            ):
                events.append(event)
        return events

    async def test_approval_request_carries_diff_and_edits(self):
        from tests.fake_llm import FakeLLM, tool_call

        write("r.txt", "alpha beta gamma")
        llm = FakeLLM(
            [tool_call("edit_file", '{"path": "r.txt", "old_text": "beta", "new_text": "BETA"}')],
            ["done"],
        )
        events = await self._run(llm, approve=lambda approval: True)
        req = next(e for e in events if e["type"] == "approval_request")
        self.assertIn("diff", req)
        self.assertIn("-alpha beta gamma", req["diff"])
        self.assertIn("+alpha BETA gamma", req["diff"])
        # approved -> file edited
        self.assertEqual((WORKSPACE / "r.txt").read_text(), "alpha BETA gamma")

    async def test_file_changed_between_preview_and_approval_refused(self):
        from tests.fake_llm import FakeLLM, tool_call

        path = write("s.txt", "original text")
        llm = FakeLLM(
            [tool_call("edit_file", '{"path": "s.txt", "old_text": "original", "new_text": "new"}')],
            ["done"],
        )

        def approve_and_tamper(approval):
            path.write_text("tampered")  # simulate an external modification
            return True

        events = await self._run(llm, approve=approve_and_tamper)
        result = next(e for e in events if e["type"] == "tool_result")
        self.assertTrue(result["denied"])
        self.assertIn("changed between preview and approval", result["result"])
        # the tampered content is left intact (no write happened)
        self.assertEqual(path.read_text(), "tampered")

    async def test_impossible_edit_returns_error_without_approval(self):
        from tests.fake_llm import FakeLLM, tool_call

        write("t.txt", "content")
        llm = FakeLLM(
            [tool_call("edit_file", '{"path": "t.txt", "old_text": "absent", "new_text": "x"}')],
            ["done"],
        )
        events = await self._run(llm, approve=lambda approval: True)
        # no approval_request because the modification is impossible
        self.assertFalse(any(e["type"] == "approval_request" for e in events))
        result = next(e for e in events if e["type"] == "tool_result")
        self.assertIn("not found", result["result"])
        self.assertEqual((WORKSPACE / "t.txt").read_text(), "content")


if __name__ == "__main__":
    unittest.main()
