import os

import httpx
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

load_dotenv()
mcp = FastMCP(name="summary_tool")


async def call_llm_generate_summarize_text(messages: list[dict]) -> dict:
    base_url = os.getenv("BASE_URL", "").rstrip("/")
    api_key = os.getenv("API_KEY", "")
    model = os.getenv("MODEL_NAME", "")
    if not all((base_url, api_key, model)):
        raise ValueError("請設定 BASE_URL、API_KEY 與 MODEL_NAME。")
    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.post(
            f"{base_url}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"},
            json={"model": model, "messages": messages, "max_tokens": 1000},
        )
        response.raise_for_status()
        return response.json()


@mcp.tool(title="自動摘要")
async def summarize_text(content: str, max_sentences: int = 3) -> str:
    """摘要輸入文字；句數是給模型的要求，結果仍需檢查。"""
    if not content.strip():
        return "輸入文字不可為空。"
    if not 1 <= max_sentences <= 10:
        raise ValueError("句數須介於 1 至 10。")
    prompt = (
        f"請將以下文字摘要為不超過 {max_sentences} 句，保留重要數據。\n"
        f"{content}"
    )
    response = await call_llm_generate_summarize_text(
        [{"role": "user", "content": prompt}]
    )
    return response["choices"][0]["message"]["content"].strip()


if __name__ == "__main__":
    mcp.run(transport="stdio")
