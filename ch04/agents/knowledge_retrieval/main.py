"""知識條目查找服務；返回來源編號，不冒稱完整 RAG。"""
from shared.protocol import serve
from shared.services import search_knowledge


async def handle(text: str, request_id: str) -> dict:
    return search_knowledge(text)


if __name__ == "__main__":
    serve("知識查找服務", "從合成 FAQ 中查找有來源的答案", "knowledge", 8001,
          ["如何重設密碼？"], handle)
