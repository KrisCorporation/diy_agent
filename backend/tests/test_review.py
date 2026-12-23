"""Regressions found while reviewing the context, edit_file and agent work."""

import unittest
from unittest import mock

from tests.base import WORKSPACE  # sets the environment before app imports
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from sqlalchemy import create_engine

from app.db import database
from app.llm import context
from app.llm.factory import create_chat_model
from app.tools.preview import preview_call
from app.tools.registry import edit_file
from app.tools.workspace import set_workspace


def turn(*results: str) -> list:
    calls = [{"name": "t", "args": {}, "id": str(i)} for i in range(len(results))]
    return [
        HumanMessage(content="go"),
        AIMessage(content="", tool_calls=calls),
        *(ToolMessage(content=r, tool_call_id=str(i)) for i, r in enumerate(results)),
    ]


class TestContextReview(unittest.TestCase):
    def test_current_result_uses_the_room_left(self):
        fitted, stats = context.fit_messages_to_budget(turn("R" * 20_000), 4000)
        self.assertGreater(len(fitted[-1].content), 15_000)
        self.assertLessEqual(stats["tokens_after"], 4000)
        self.assertFalse(stats["oversized"])

    def test_small_result_stays_whole(self):
        fitted, _ = context.fit_messages_to_budget(
            turn("s" * 800, "R" * 20_000), 2000
        )
        self.assertEqual(fitted[-2].content, "s" * 800)
        self.assertIn("20000 caractères", fitted[-1].content)

    def test_current_result_can_shrink_below_the_old_result_preview(self):
        fitted, stats = context.fit_messages_to_budget(turn("R" * 2000), 100)
        self.assertLess(len(fitted[-1].content), context.TOOL_RESULT_PREVIEW)
        self.assertLessEqual(stats["tokens_after"], 100)
        self.assertFalse(stats["oversized"])

    def test_truncation_note_is_counted_when_fitting_budget(self):
        messages = [
            HumanMessage(content="x" * 944),
            AIMessage(
                content="",
                tool_calls=[{"name": "t", "args": {}, "id": "0"}],
            ),
            ToolMessage(content="R" * 80, tool_call_id="0"),
        ]
        fitted, stats = context.fit_messages_to_budget(messages, 256)
        self.assertLess(len(fitted[-1].content), 80)
        self.assertLessEqual(stats["tokens_after"], 256)
        self.assertEqual(stats["shortened_tools"], 1)
        self.assertFalse(stats["oversized"])

    def test_truncation_preserves_message_metadata(self):
        msg = ToolMessage(
            content="R" * 1000,
            tool_call_id="0",
            name="tool",
            additional_kwargs={"source": "test"},
        )
        truncated = context._truncate_result(msg, 100)
        self.assertEqual(truncated.name, "tool")
        self.assertEqual(truncated.additional_kwargs["source"], "test")
        self.assertEqual(truncated.additional_kwargs["original_length"], 1000)

    def test_second_pass_keeps_the_original_length(self):
        first, _ = context.fit_messages_to_budget(turn("R" * 20_000), 4000)
        second, stats = context.fit_messages_to_budget(first, 1000)
        self.assertIn("20000 caractères", second[-1].content)
        self.assertEqual(stats["shortened_tools"], 0)  # already counted

    def test_failed_detection_is_not_cached(self):
        ok = mock.Mock(status_code=200)
        ok.json.return_value = {"parameters": "num_ctx 8192"}
        with mock.patch("httpx.post", side_effect=OSError):
            self.assertIsNone(context._fetch_ollama_num_ctx("http://x", "retry"))
        with mock.patch("httpx.post", return_value=ok):
            detected = context._fetch_ollama_num_ctx("http://x", "retry")
            self.assertEqual(detected, 8192)


class TestPreviewReview(unittest.TestCase):
    def setUp(self):
        set_workspace(str(WORKSPACE))

    def test_no_final_newline(self):
        (WORKSPACE / "n.txt").write_text("a\nb")
        preview = preview_call(
            "edit_file", {"path": "n.txt", "old_text": "b", "new_text": "c"}
        )
        diff = preview["diff"]
        self.assertIn("-b\n", diff)
        self.assertIn("+c\n", diff)

    def test_invalid_calls_return_an_error(self):
        (WORKSPACE / "bin").write_bytes(b"\xff\xfe")
        for name, args in [
            ("write_file", {}),
            ("write_file", {"path": "z", "content": {"a": 1}}),
            ("write_file", {"path": ".", "content": "x"}),
            (
                "edit_file",
                {"path": "bin", "old_text": "a", "new_text": "b"},
            ),
        ]:
            self.assertTrue(preview_call(name, args)["error"], (name, args))

    def test_binary_file_can_be_replaced(self):
        (WORKSPACE / "bin2").write_bytes(b"\xff\xfe")
        preview = preview_call("write_file", {"path": "bin2", "content": "x"})
        self.assertIsNone(preview["error"])
        self.assertIn("binaire", preview["diff"])

    def test_crlf_is_preserved(self):
        (WORKSPACE / "crlf").write_bytes(b"a\r\nb\r\n")
        edit_file.invoke(
            {"path": "crlf", "old_text": "a\nb", "new_text": "z\ny"}
        )
        self.assertEqual((WORKSPACE / "crlf").read_bytes(), b"z\r\ny\r\n")

        edit_file.invoke(
            {"path": "crlf", "old_text": "z", "new_text": "x\nw"}
        )
        self.assertEqual((WORKSPACE / "crlf").read_bytes(), b"x\r\nw\r\ny\r\n")

    def test_mixed_line_endings_prefer_an_exact_match(self):
        (WORKSPACE / "mixed").write_bytes(b"a\r\nb\nc\r\n")
        args = {"path": "mixed", "old_text": "b\nc", "new_text": "B\nC"}
        self.assertIsNone(preview_call("edit_file", args)["error"])
        edit_file.invoke(args)
        self.assertEqual((WORKSPACE / "mixed").read_bytes(), b"a\r\nB\nC\r\n")


class TestTemperature(unittest.TestCase):
    def test_none_leaves_the_model_default(self):
        self.assertIsNone(create_chat_model("ollama", "m").temperature)
        explicit = create_chat_model("ollama", "m", temperature=0.0)
        self.assertEqual(explicit.temperature, 0.0)

    def test_mistral_none_omits_temperature_from_request_params(self):
        with mock.patch("app.llm.factory.get_settings") as get_settings:
            get_settings.return_value.mistral_api_key = "test"
            default = create_chat_model("mistral", "m")
            explicit = create_chat_model("mistral", "m", temperature=0.0)

        self.assertIsNone(default.temperature)
        self.assertNotIn("temperature", default._default_params)
        self.assertNotIn("temperature", default._get_invocation_params())
        self.assertEqual(explicit._default_params["temperature"], 0.0)

    def test_migration_keeps_values_and_allows_null(self):
        engine = create_engine(f"sqlite:///{WORKSPACE.parent}/v1.db")
        self.addCleanup(engine.dispose)
        with engine.begin() as conn:
            conn.exec_driver_sql(
                "CREATE TABLE agents ("
                "id INTEGER PRIMARY KEY, tools TEXT, temperature FLOAT NOT NULL)"
            )
            conn.exec_driver_sql("INSERT INTO agents VALUES (1, '[]', 0.3)")
            conn.exec_driver_sql("PRAGMA user_version = 1")
        with mock.patch.object(database, "engine", engine):
            database._migrate()
            database._migrate()  # idempotent
        with engine.begin() as conn:
            conn.exec_driver_sql(
                "INSERT INTO agents (id, tools) VALUES (2, 'null')"
            )
            rows = conn.exec_driver_sql(
                "SELECT tools, temperature FROM agents ORDER BY id"
            ).all()
            self.assertEqual(
                [tuple(r) for r in rows], [("[]", 0.3), ("null", None)]
            )
            version = conn.exec_driver_sql("PRAGMA user_version").scalar()
            self.assertEqual(version, 2)


if __name__ == "__main__":
    unittest.main()
