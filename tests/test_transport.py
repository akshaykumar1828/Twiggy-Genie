import os
import unittest

from fastapi.testclient import TestClient
from backend.app.main import app
from genie.client import connect


class ProtocolTests(unittest.TestCase):
    def test_mcp(self):
        if not os.environ.get("DATABASE_URL", "").startswith("sqlite:////"):
            self.skipTest("Use an isolated temporary SQLite file")
        with TestClient(app, base_url="http://localhost:8080") as client:
            self.assertEqual(client.post("/mcp").status_code, 401)
            token = client.post("/api/eval/token", json={}).json()["token"]
            client.portal.call(self.exercise, token)

    async def exercise(self, token):
        async with connect(app, token) as session:
            tools = (await session.list_tools()).tools
            self.assertGreaterEqual(len(tools), 8)
            for tool in tools:
                self.assertTrue(tool.outputSchema["properties"])
            result = await session.call_tool("view_cart", {})
            self.assertFalse(result.isError, result.content)
            self.assertEqual(result.structuredContent["items"], [])
            refused = await session.call_tool("place_order", {"confirmation_id": "invalid"})
            self.assertTrue(refused.isError)
