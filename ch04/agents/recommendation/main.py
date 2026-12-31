"""依合成型錄進行字詞匹配；不作個人化推薦。"""
from shared.protocol import serve
from shared.services import recommend_products


async def handle(text: str, request_id: str) -> dict:
    return recommend_products(text)


if __name__ == "__main__":
    serve("產品篩選服務", "依查詢字詞篩選合成產品型錄", "recommendation", 8003,
          ["推薦雲端儲存方案"], handle)
