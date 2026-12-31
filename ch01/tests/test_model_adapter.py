import importlib.util
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx

ROOT = Path(__file__).resolve().parents[1]


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


client = load_module("chart_client", ROOT / "mcp_chart_client/client.py")
summary = load_module("summary_server", ROOT / "summarize_text/server.py")


class AdapterTests(unittest.IsolatedAsyncioTestCase):
    async def test_client_tool_loop(self):
        call = {"id": "test-1", "type": "function", "function": {
            "name": "draw_chart", "arguments": '{"data":[100,120,130]}' }}
        responses = [
            {"choices": [{"message": {"content": None, "tool_calls": [call],
                                      "reasoning_content": "測試用內容"}}]},
            {"choices": [{"message": {"content": "圖表已產生。"}}]},
        ]
        with patch.object(client, "call_llm_with_tools", new=AsyncMock(side_effect=responses)) as model:
            await client.main(False)
            messages = model.await_args_list[1].args[0]
            self.assertEqual(messages[-1]["role"], "tool")
            self.assertEqual(messages[-1]["tool_call_id"], "test-1")
            self.assertNotIn(str(ROOT), messages[-1]["content"])
            self.assertEqual(messages[-2]["reasoning_content"], "測試用內容")

    async def test_multiple_tool_results_keep_their_ids(self):
        calls = [
            {"id": "chart-a", "type": "function", "function": {
                "name": "draw_chart", "arguments": '{"data":[100,120,130]}' }},
            {"id": "chart-b", "type": "function", "function": {
                "name": "draw_chart", "arguments": '{"data":[90,80,70]}' }},
        ]
        responses = [
            {"choices": [{"message": {"content": None, "tool_calls": calls}}]},
            {"choices": [{"message": {"content": "兩張圖表已產生。"}}]},
        ]
        with patch.object(client, "call_llm_with_tools", new=AsyncMock(side_effect=responses)) as model:
            await client.main(False)
            messages = model.await_args_list[1].args[0]
            self.assertEqual([m["tool_call_id"] for m in messages[-2:]], ["chart-a", "chart-b"])
            self.assertTrue(all(m["role"] == "tool" for m in messages[-2:]))

    async def test_summary_adapter(self):
        def respond(request):
            self.assertEqual(request.url.path, "/v1/chat/completions")
            self.assertEqual(request.headers["Authorization"], "Bearer test-key")
            return httpx.Response(200, json={"choices": [{"message": {"content": "銷售量合計 520。"}}]})

        real_client = httpx.AsyncClient
        def mock_client(**kwargs):
            return real_client(transport=httpx.MockTransport(respond), **kwargs)

        with patch.dict(os.environ, {"BASE_URL": "https://example.invalid/v1",
                                     "API_KEY": "test-key", "MODEL_NAME": "test-model"}):
            with patch.object(summary.httpx, "AsyncClient", side_effect=mock_client):
                result = await summary.summarize_text("銷售量合計 520。")
                self.assertEqual(result, "銷售量合計 520。")
