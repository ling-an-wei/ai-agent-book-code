"""讀取本章圖表服務公開的工具、資源與提示範本。"""

import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent


async def main() -> None:
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(ROOT / "chartgen" / "server.py")],
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            initialized = await session.initialize()
            print("協議版本：" + initialized.protocolVersion)

            tools = await session.list_tools()
            for tool in tools.tools:
                required = ", ".join(tool.inputSchema.get("required", []))
                print(f"工具：{tool.name}；必要輸入：{required}")

            resources = await session.list_resources()
            for resource in resources.resources:
                print("資源：" + str(resource.uri))
            config = await session.read_resource("chart://latest-config")
            settings = json.loads(config.contents[0].text)
            print("預設標題：" + settings["title"])

            prompts = await session.list_prompts()
            for prompt in prompts.prompts:
                print("提示範本：" + prompt.name)
            selected = await session.get_prompt("chart_prompt")
            print("範本內容：" + selected.messages[0].content.text)


if __name__ == "__main__":
    asyncio.run(main())
