"""Tests for per-agent tool selection (chantier 2).

Semantics: tools = null -> every tool, [] -> no tool, ["a"] -> only "a".
"""

import json
import unittest

import tests.base  # noqa: F401  (throwaway DB + workspace, env set first)

from sqlalchemy import text

from app.db.database import Agent, SessionLocal, engine, init_db, _migrate, utcnow
from app.api.agents import agent_to_response


def make_agent(tools_json: str) -> Agent:
    now = utcnow()
    return Agent(
        name="t",
        description="",
        system_prompt="",
        provider="ollama",
        model="",
        temperature=0.7,
        tools=tools_json,
        workspace="",
        created_at=now,
        updated_at=now,
    )


class ToolsSemanticsTest(unittest.TestCase):
    """agent_to_response must reflect null / [] / list distinctly."""

    def test_null_means_every_tool(self):
        agent = make_agent("null")
        self.assertIsNone(agent_to_response(agent)["tools"])

    def test_empty_list_means_no_tool(self):
        agent = make_agent("[]")
        self.assertEqual(agent_to_response(agent)["tools"], [])

    def test_list_means_those_tools(self):
        agent = make_agent('["read_file", "bash"]')
        self.assertEqual(agent_to_response(agent)["tools"], ["read_file", "bash"])


class MigrationTest(unittest.TestCase):
    """The v1 migration converts legacy \"[]\" (which meant 'every tool') to 'null'."""

    def setUp(self):
        init_db()
        with SessionLocal() as db:
            db.query(Agent).delete()
            db.commit()

    def _set_version(self, v: int) -> None:
        with engine.connect() as conn:
            conn.exec_driver_sql(f"PRAGMA user_version = {v}")
            conn.commit()

    def _add_agent(self, tools: str) -> int:
        with SessionLocal() as db:
            agent = make_agent(tools)
            agent.name = f"a-{tools}"
            db.add(agent)
            db.commit()
            return agent.id

    def _tools_of(self, agent_id: int) -> str:
        with SessionLocal() as db:
            return db.get(Agent, agent_id).tools

    def test_migration_converts_legacy_empty_list(self):
        self._set_version(0)
        legacy_id = self._add_agent("[]")  # legacy: meant "every tool"
        _migrate()
        # Legacy "[]" became "null" so the agent keeps every tool
        self.assertEqual(self._tools_of(legacy_id), "null")
        with engine.connect() as conn:
            version = conn.exec_driver_sql("PRAGMA user_version").scalar()
        self.assertEqual(version, 2)

    def test_migration_is_idempotent(self):
        self._set_version(0)
        agent_id = self._add_agent("[]")
        _migrate()
        _migrate()  # second run must not change anything
        self.assertEqual(self._tools_of(agent_id), "null")

    def test_migration_preserves_explicit_lists(self):
        self._set_version(0)
        listed_id = self._add_agent('["read_file"]')
        _migrate()
        # An explicit list is left untouched
        self.assertEqual(self._tools_of(listed_id), '["read_file"]')

    def test_migration_skips_when_already_versioned(self):
        self._set_version(1)
        agent_id = self._add_agent("[]")  # simulate a deliberate "no tool" agent
        _migrate()
        # Already at v1: the migration does not run, "[]" stays "[]" (no tool)
        self.assertEqual(self._tools_of(agent_id), "[]")


class RunnerEnforcementTest(unittest.TestCase):
    """The runner refuses tools outside the agent's allowed list."""

    def _run(self, llm, **kwargs):
        import asyncio
        from unittest.mock import patch
        from app.agents import runner
        from app.agents.parts import Parts
        from tests.base import WORKSPACE

        async def collect():
            with patch.object(runner, "create_chat_model", lambda **_: llm):
                parts = Parts()
                async for event in runner.run_agent_stream(
                    "hi", "ollama", workspace=str(WORKSPACE), **kwargs
                ):
                    parts.add(event)
                return parts

        return asyncio.run(collect())

    def test_agent_limited_to_read_file_cannot_run_bash(self):
        from tests.fake_llm import FakeLLM, tool_call

        llm = FakeLLM([tool_call("bash", '{"command": "ls"}')], ["done"])
        parts = self._run(llm, tool_names=["read_file"])
        self.assertIn("not available", parts.items[0]["result"])

    def test_allowed_tool_is_executed(self):
        from tests.fake_llm import FakeLLM, tool_call

        llm = FakeLLM([tool_call("calculate", '{"expression": "2+2"}')], ["4"])
        parts = self._run(llm, tool_names=["calculate"])
        self.assertEqual(parts.items[0]["result"], "4")

    def test_empty_list_means_no_tool(self):
        from tests.fake_llm import FakeLLM, tool_call

        llm = FakeLLM([tool_call("calculate", '{"expression": "2+2"}')], ["done"])
        parts = self._run(llm, tool_names=[])
        self.assertIn("not available", parts.items[0]["result"])


if __name__ == "__main__":
    unittest.main()
