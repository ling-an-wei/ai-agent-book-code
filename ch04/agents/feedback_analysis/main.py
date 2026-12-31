"""按時間窗口統計回饋；不由少量樣本推算滿意度。"""
from shared.protocol import serve
from shared.services import analyse_feedback


async def handle(text: str, request_id: str) -> dict:
    return analyse_feedback(text)


if __name__ == "__main__":
    serve("回饋統計服務", "按期間統計已記錄回饋", "analysis", 8005,
          ["分析近7天的回饋"], handle)
