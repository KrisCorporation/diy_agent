import json
import unittest
from unittest.mock import patch

import tests.base  # noqa: F401  (environment first)
from fastapi.testclient import TestClient

from app.agents import runner
from app.db.database import init_db
from app.main import app
from tests.fake_llm import FakeLLM, tool_call

init_db()
client = TestClient(app)  # no "with": MCP servers are not started


class GuardTest(unittest.TestCase):
    def execute(self, headers=None, **body):
        body = {"name": "calculate", "arguments": {"expression": "1+1"}, **body}
        return client.post("/api/tools/execute", json=body, headers=headers).status_code

    def test_foreign_host_and_origin(self):
        self.assertEqual(self.execute(), 200)
        self.assertEqual(self.execute({"Host": "evil.example"}), 400)
        self.assertEqual(self.execute({"Origin": "http://evil.example"}), 403)
        self.assertEqual(self.execute({"Origin": "http://localhost:5173"}), 200)

    def test_sensitive_tool_needs_confirmation(self):
        arguments = {"command": "true"}
        self.assertEqual(self.execute(name="bash", arguments=arguments), 403)

    def test_env_injection(self):
        payload = {"ollama_model": "x\nOLLAMA_BASE_URL=http://evil.example"}
        self.assertEqual(client.put("/api/settings", json=payload).status_code, 422)


class AgentTemperatureTest(unittest.TestCase):
    def test_null_zero_and_absent_are_distinct(self):
        response = client.post("/api/agents/", json={"name": "temperature-test"})
        self.assertEqual(response.status_code, 200, response.text)
        agent = response.json()
        self.addCleanup(client.delete, f"/api/agents/{agent['id']}")
        self.assertIsNone(agent["temperature"])

        def update(payload):
            response = client.put(f"/api/agents/{agent['id']}", json=payload)
            self.assertEqual(response.status_code, 200, response.text)
            return response.json()

        self.assertEqual(update({"temperature": 0.0})["temperature"], 0.0)
        self.assertEqual(update({"model": "other"})["temperature"], 0.0)
        self.assertIsNone(update({"temperature": None})["temperature"])


class ChatTest(unittest.TestCase):
    def chat(self, llm, **body):
        def create(**kwargs):
            self.model_args = kwargs
            return llm

        with patch.object(runner, "create_chat_model", create):
            response = client.post("/api/chat/stream", json={"use_rag": False, **body})
        self.assertEqual(response.status_code, 200, response.text)
        return [json.loads(line[6:]) for line in response.text.splitlines() if line]

    def test_agent_model_and_persisted_history(self):
        agent = client.post(
            "/api/agents/", json={"name": "m", "model": "lfm3:fast"}
        ).json()
        first = FakeLLM([tool_call("calculate", '{"expression": "2"}')], ["two"])
        events = self.chat(first, message="one", agent_id=agent["id"])
        self.assertEqual(self.model_args["model"], "lfm3:fast")
        self.assertEqual(events[-1]["type"], "done")

        second = FakeLLM(["ok"])
        self.chat(second, message="next", conversation_id=events[0]["conversation_id"])
        self.assertEqual(
            [m.type for m in second.seen[0]],
            ["system", "human", "ai", "tool", "ai", "human"],
        )

    def test_partial_answer_is_saved_on_error(self):
        class Failing(FakeLLM):
            async def astream(self, messages):
                async for chunk in super().astream(messages):
                    yield chunk
                raise RuntimeError("boom")

        events = self.chat(Failing(["partial"]), message="x")
        self.assertEqual(events[-1], {"type": "error", "message": "boom"})
        saved = client.get(f"/api/chat/conversations/{events[0]['conversation_id']}")
        self.assertEqual(saved.json()["messages"][-1]["content"], "partial")


if __name__ == "__main__":
    unittest.main()
