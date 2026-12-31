import asyncio
import importlib.util
import sys
import unittest
from contextlib import AsyncExitStack
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


class ServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_chart_contract(self):
        async with AsyncExitStack() as stack:
            params = StdioServerParameters(command=sys.executable, args=[str(ROOT / "chartgen/server.py")])
            read, write = await stack.enter_async_context(stdio_client(params))
            session = await stack.enter_async_context(ClientSession(read, write))
            await session.initialize()
            tools = await session.list_tools()
            self.assertEqual({t.name for t in tools.tools}, {"draw_chart", "draw_chart_with_config"})
            resource = await session.read_resource("chart://latest-config")
            self.assertIn("每月銷售折線圖", resource.contents[0].text)
            prompts = await session.list_prompts()
            self.assertEqual(prompts.prompts[0].name, "chart_prompt")
            result = await session.call_tool("draw_chart_with_config", {"data": [10, 20, 15]})
            self.assertFalse(result.isError)
            self.assertTrue(Path(result.content[0].text).is_file())
            bad = await session.call_tool("draw_chart", {"data": []})
            self.assertTrue(bad.isError)

    async def test_summary_empty(self):
        async with AsyncExitStack() as stack:
            params = StdioServerParameters(command=sys.executable, args=[str(ROOT / "summarize_text/server.py")])
            read, write = await stack.enter_async_context(stdio_client(params))
            session = await stack.enter_async_context(ClientSession(read, write))
            await session.initialize()
            result = await session.call_tool("summarize_text", {"content": ""})
            self.assertFalse(result.isError)
            self.assertIn("不可為空", result.content[0].text)


if __name__ == "__main__":
    unittest.main()
