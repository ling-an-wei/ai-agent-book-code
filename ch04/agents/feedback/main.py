"""將回饋分類並以請求識別碼記錄。"""
from shared.protocol import serve
from shared.services import record_feedback


async def handle(text: str, request_id: str) -> dict:
    return await record_feedback(text, request_id)


if __name__ == "__main__":
    serve("回饋記錄服務", "標記回饋並保存可追查的記錄", "feedback", 8004,
          ["我要反映重複扣款"], handle)
