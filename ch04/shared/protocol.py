"""A2A 1.0 JSON-RPC 的本機服務與用戶端接線。"""

from __future__ import annotations

import json
import logging
from collections.abc import Awaitable, Callable

import httpx
import uvicorn
from a2a.client import A2ACardResolver, ClientConfig, create_client
from a2a.helpers import get_artifact_text, get_message_text, new_text_message
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import (
    AgentCapabilities, AgentCard, AgentInterface, AgentSkill, Role,
    SendMessageRequest,
)
from starlette.applications import Starlette

from .database import init_db

logger = logging.getLogger(__name__)
Handler = Callable[[str, str], Awaitable[dict]]


class ServiceExecutor(AgentExecutor):
    def __init__(self, handler: Handler):
        self.handler = handler

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        text = get_message_text(context.message).strip() if context.message else ""
        request_id = context.message.message_id if context.message else ""
        try:
            result = await self.handler(text, request_id)
            payload = {"ok": True, "result": result}
        except ValueError as exc:
            payload = {"ok": False, "error": str(exc)}
        except Exception:
            logger.exception("服務處理失敗")
            payload = {"ok": False, "error": "服務暫時無法處理請求"}
        await event_queue.enqueue_event(new_text_message(json.dumps(payload, ensure_ascii=False)))

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        raise NotImplementedError("本章的同步訊息不支援取消")


def make_card(name: str, description: str, skill_id: str, port: int, examples: list[str]) -> AgentCard:
    url = f"http://127.0.0.1:{port}"
    return AgentCard(
        name=name,
        description=description,
        version="1.0.0",
        default_input_modes=["text/plain"],
        default_output_modes=["text/plain"],
        capabilities=AgentCapabilities(streaming=False),
        supported_interfaces=[
            AgentInterface(
                protocol_binding="JSONRPC", url=url, protocol_version="1.0"
            )
        ],
        skills=[
            AgentSkill(
                id=skill_id, name=name, description=description,
                tags=["客服", skill_id], examples=examples,
            )
        ],
    )


def serve(name: str, description: str, skill_id: str, port: int,
          examples: list[str], handler: Handler) -> None:
    init_db()
    card = make_card(name, description, skill_id, port, examples)
    request_handler = DefaultRequestHandler(
        agent_executor=ServiceExecutor(handler),
        task_store=InMemoryTaskStore(),
        agent_card=card,
    )
    routes = create_agent_card_routes(card)
    routes.extend(create_jsonrpc_routes(request_handler, "/"))
    uvicorn.run(Starlette(routes=routes), host="127.0.0.1", port=port, log_level="warning")


async def send_a2a(base_url: str, text: str, message_id: str | None = None) -> dict:
    """先讀 Agent Card，再依其宣告的 JSON-RPC 介面送出訊息。"""
    async with httpx.AsyncClient(timeout=12.0) as http:
        card = await A2ACardResolver(httpx_client=http, base_url=base_url).get_agent_card()
        if not any(i.protocol_binding == "JSONRPC" and i.protocol_version == "1.0"
                   and i.url.rstrip("/") == base_url.rstrip("/") for i in card.supported_interfaces):
            raise ValueError("Agent Card 沒有宣告預期的本機 A2A 介面")
        client = await create_client(agent=card, client_config=ClientConfig(streaming=False, httpx_client=http))
        try:
            message = new_text_message(text, role=Role.ROLE_USER)
            if message_id:
                message.message_id = message_id
            response_text = ""
            async for chunk in client.send_message(SendMessageRequest(message=message)):
                kind = chunk.WhichOneof("payload")
                if kind == "message":
                    response_text = get_message_text(chunk.message)
                elif kind == "task":
                    for artifact in chunk.task.artifacts:
                        response_text = get_artifact_text(artifact)
            if not response_text:
                raise ValueError("下游沒有回傳可讀結果")
            payload = json.loads(response_text)
            if not isinstance(payload, dict) or "ok" not in payload:
                raise ValueError("下游回應不符合本章的資料契約")
            return payload
        finally:
            await client.close()
