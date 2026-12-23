"""Tests for the agent-factory MCP server (create_agent with approval)."""

import unittest

import tests.base  # noqa: F401  (throwaway DB + workspace)

from app.db.database import Agent, SessionLocal, init_db
from app.mcp_servers.agent_factory import create_agent
from app.tools.registry import (
    clear_mcp_tools,
    register_mcp_tools,
    tool_requires_approval,
)


def count_agents(name: str) -> int:
    with SessionLocal() as db:
        return db.query(Agent).filter(Agent.name == name).count()


class CreateAgentToolTest(unittest.TestCase):
    def setUp(self):
        init_db()
        with SessionLocal() as db:
            db.query(Agent).filter(Agent.name.like("Test%")).delete()
            db.commit()

    def test_create_agent_success(self):
        result = create_agent(
            name="TestTraducteur",
            description="Expert en traduction",
            system_prompt="Tu traduis.",
        )
        self.assertIn("Created agent", result)
        self.assertEqual(count_agents("TestTraducteur"), 1)

    def test_create_agent_duplicate_refused(self):
        create_agent(name="TestDup", description="d1")
        result = create_agent(name="TestDup", description="d2")
        self.assertIn("already exists", result)
        self.assertEqual(count_agents("TestDup"), 1)  # not duplicated

    def test_create_agent_requires_name_and_description(self):
        self.assertIn("name", create_agent(name="", description="d"))
        self.assertIn("description", create_agent(name="TestX", description=""))

    def test_create_agent_bad_provider(self):
        result = create_agent(name="TestY", description="d", provider="bogus")
        self.assertIn("provider", result)


class CreateAgentApprovalTest(unittest.TestCase):
    """Registering the factory as untrusted must make its tools require approval."""

    def tearDown(self):
        clear_mcp_tools()

    def test_untrusted_registration_requires_approval(self):
        from langchain_core.tools import tool as lc_tool

        @lc_tool
        def create_agent(name: str) -> str:
            """Create an agent."""
            return name

        self.assertFalse(tool_requires_approval("create_agent"))
        register_mcp_tools([create_agent], "agent_factory", trusted=False)
        self.assertTrue(tool_requires_approval("create_agent"))

    def test_trusted_registration_does_not_require_approval(self):
        from langchain_core.tools import tool as lc_tool

        @lc_tool
        def list_databases() -> str:
            """List DBs."""
            return "[]"

        register_mcp_tools([list_databases], "sqlite", trusted=True)
        self.assertFalse(tool_requires_approval("list_databases"))


if __name__ == "__main__":
    unittest.main()
