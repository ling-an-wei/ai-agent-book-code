"""模型可輔助模糊路由；確定性規則優先。"""
import httpx

from shared.protocol import send_a2a, serve
from shared.services import route_request

ENDPOINTS = {
    "knowledge": "http://127.0.0.1:8001",
    "recommendation": "http://127.0.0.1:8003",
    "feedback": "http://127.0.0.1:8004",
    "analysis": "http://127.0.0.1:8005",
}


async def handle(text: str, request_id: str) -> dict:
    route, reason = await route_request(text)
    if route is None:
        return {"route": "clarify", "reason": reason, "status": "needs_input",
                "reply": "請說明要查詢知識、篩選產品、提交回饋，還是查看回饋統計。"}
    try:
        downstream = await send_a2a(ENDPOINTS[route], text, request_id)
    except (httpx.HTTPError, ValueError, TimeoutError):
        return {"route": route, "reason": reason, "status": "unavailable",
                "reply": "下游服務暫時無法回應；本次請求未宣稱成功。"}
    if not downstream["ok"]:
        return {"route": route, "reason": reason, "status": "rejected",
                "error": downstream.get("error", "下游拒絕請求")}
    return {"route": route, "reason": reason, "status": "completed",
            "data": downstream["result"]}


if __name__ == "__main__":
    serve("客服協調器", "接收請求並轉交一項明確的客服服務", "coordinator", 8000,
          ["如何重設密碼？", "推薦雲端儲存方案", "我要反映重複扣款"], handle)
