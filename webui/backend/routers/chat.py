"""SSE streaming chat endpoint.

Routes incoming messages to the appropriate agent (Hermes Agent or a
registered Dify agent), supports ``@agent`` mentions for agent-to-agent
switching, and streams the response back to the client via Server-Sent
Events.
"""
import json
import logging

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from config import (
    DIFY_API_BASE,
    DIFY_USER,
    HERMES_API_KEY,
    HERMES_API_URL,
    HERMES_MODEL,
)
from database import connect, now_iso
from models import ChatRequest
from routers.models import resolve_model_ref
from services import dify_service, hermes_service, model_service
from services.agent_router import (
    SYSTEM_HERMES_AGENT,
    parse_agent_mention,
    resolve_agent,
)

logger = logging.getLogger(__name__)
router = APIRouter()

_SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


def _sse(data: dict) -> str:
    """Serialize a dict as a single SSE ``data:`` frame."""
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"


async def _get_agent_by_id(agent_id: str, db) -> dict:
    """Look up an agent by id. Returns the system Hermes agent by default."""
    if not agent_id or agent_id == SYSTEM_HERMES_AGENT["id"]:
        return dict(SYSTEM_HERMES_AGENT)

    cursor = await db.execute("SELECT * FROM agents WHERE id = ?", (agent_id,))
    row = await cursor.fetchone()
    await cursor.close()
    if row:
        d = dict(row)
        d["is_system"] = False
        return d
    return dict(SYSTEM_HERMES_AGENT)


@router.post("/chat/stream")
async def chat_stream(request: ChatRequest):
    """Stream a chat response for a conversation.

    Request body: ``{conversation_id, message, agent_id?}``

    SSE frames emitted:
      - ``{"type":"agent_info","agent_name","agent_type"}``
      - ``{"type":"chunk","content"}``  (repeated)
      - ``{"type":"done","conversation_id"}``
      - ``{"type":"error","message"}``
    """
    # ------------------------------------------------------------------
    # Pre-stream setup: resolve the target agent and persist the user
    # message. This runs before the StreamingResponse body starts.
    # ------------------------------------------------------------------
    async with connect() as db:
        cursor = await db.execute(
            "SELECT * FROM conversations WHERE id = ?", (request.conversation_id,)
        )
        conv = await cursor.fetchone()
        await cursor.close()
        if not conv:
            raise HTTPException(status_code=404, detail="Conversation not found")
        conv = dict(conv)

        # Determine the target agent: explicit param > conversation's > hermes.
        agent_id = request.agent_id or conv.get("agent_id") or "hermes"
        agent = await _get_agent_by_id(agent_id, db)

        # @-mention overrides the target agent.
        mentioned_name, cleaned_message = parse_agent_mention(request.message)
        if mentioned_name:
            resolved = await resolve_agent(mentioned_name, db)
            if resolved:
                agent = resolved

        # The actual content sent to the agent is the cleaned message;
        # if no mention was found, use the original message verbatim.
        message_content = cleaned_message if mentioned_name else request.message
        if not message_content.strip():
            message_content = request.message

        # Persist the user message.
        await db.execute(
            "INSERT INTO messages (conversation_id, role, content, agent_id, created_at) "
            "VALUES (?, 'user', ?, NULL, ?)",
            (request.conversation_id, message_content, now_iso()),
        )
        await db.execute(
            "UPDATE conversations SET updated_at = ? WHERE id = ?",
            (now_iso(), request.conversation_id),
        )
        await db.commit()

        agent_id_final = agent["id"]
        agent_type = agent["agent_type"]
        agent_name = agent["name"]
        dify_api_key = agent.get("dify_api_key")
        dify_api_base = agent.get("dify_api_base") or DIFY_API_BASE
        dify_user = agent.get("dify_user") or DIFY_USER

    # ------------------------------------------------------------------
    # Build the streaming generator. Uses short-lived connections so the
    # long-lived stream does not hold a single DB connection open.
    # ------------------------------------------------------------------
    conversation_id = request.conversation_id

    async def event_generator():
        collected: list[str] = []
        try:
            yield _sse(
                {
                    "type": "agent_info",
                    "agent_name": agent_name,
                    "agent_type": agent_type,
                    "agent_id": agent_id_final,
                }
            )

            if agent_type == "hermes":
                # Build the OpenAI-style message history from the DB.
                async with connect() as db:
                    cursor = await db.execute(
                        "SELECT role, content FROM messages WHERE conversation_id = ? "
                        "ORDER BY id ASC",
                        (conversation_id,),
                    )
                    rows = await cursor.fetchall()
                    await cursor.close()
                messages = [{"role": r["role"], "content": r["content"]} for r in rows]

                # Resolve the requested model reference to a provider and raw model id.
                provider_id, raw_model_id, provider = await resolve_model_ref(
                    request.model or None
                )

                if provider_id == "hermes":
                    async for chunk in hermes_service.stream_chat(
                        messages,
                        model=raw_model_id,
                        api_key=HERMES_API_KEY,
                        api_url=HERMES_API_URL,
                    ):
                        collected.append(chunk)
                        yield _sse({"type": "chunk", "content": chunk})
                else:
                    async for chunk in model_service.stream_chat(
                        messages,
                        model=raw_model_id,
                        api_base=provider["api_base"],
                        api_key=provider["api_key"] or None,
                    ):
                        collected.append(chunk)
                        yield _sse({"type": "chunk", "content": chunk})

            elif agent_type == "dify":
                if not dify_api_key:
                    yield _sse(
                        {"type": "error", "message": "Dify agent has no API key configured"}
                    )
                    return

                # Fetch any existing Dify conversation id for this pair.
                async with connect() as db:
                    cursor = await db.execute(
                        "SELECT dify_conversation_id FROM dify_conversation_mappings "
                        "WHERE conversation_id = ? AND agent_id = ?",
                        (conversation_id, agent_id_final),
                    )
                    row = await cursor.fetchone()
                    await cursor.close()
                existing_dify_id = row["dify_conversation_id"] if row else None

                new_dify_id = None
                async for event in dify_service.stream_chat(
                    query=message_content,
                    user=dify_user,
                    conversation_id=existing_dify_id,
                    api_key=dify_api_key,
                    api_base=dify_api_base,
                ):
                    etype = event.get("type")
                    if etype == "content":
                        collected.append(event["content"])
                        yield _sse({"type": "chunk", "content": event["content"]})
                    elif etype == "conversation_id":
                        new_dify_id = event.get("conversation_id")
                    elif etype == "done":
                        # Continue; we emit our own done frame at the end.
                        continue
                    elif etype == "error":
                        yield _sse(
                            {"type": "error", "message": event.get("message", "Dify error")}
                        )
                        return

                # Persist the Dify conversation id mapping if new/changed.
                if new_dify_id and new_dify_id != existing_dify_id:
                    async with connect() as db:
                        await db.execute(
                            "INSERT INTO dify_conversation_mappings "
                            "(conversation_id, agent_id, dify_conversation_id) "
                            "VALUES (?, ?, ?) "
                            "ON CONFLICT(conversation_id, agent_id) "
                            "DO UPDATE SET dify_conversation_id = excluded.dify_conversation_id",
                            (conversation_id, agent_id_final, new_dify_id),
                        )
                        await db.commit()
            else:
                yield _sse(
                    {"type": "error", "message": f"Unknown agent type: {agent_type}"}
                )
                return

            # Persist the full assistant response.
            full_response = "".join(collected)
            if full_response:
                async with connect() as db:
                    await db.execute(
                        "INSERT INTO messages (conversation_id, role, content, agent_id, created_at) "
                        "VALUES (?, 'assistant', ?, ?, ?)",
                        (conversation_id, full_response, agent_id_final, now_iso()),
                    )
                    await db.execute(
                        "UPDATE conversations SET updated_at = ? WHERE id = ?",
                        (now_iso(), conversation_id),
                    )
                    await db.commit()

            yield _sse({"type": "done", "conversation_id": conversation_id})

        except Exception as exc:  # noqa: BLE001 - surface to client over SSE
            logger.exception("Error during chat streaming")
            # Best-effort persist of partial content.
            if collected:
                full_response = "".join(collected)
                try:
                    async with connect() as db:
                        await db.execute(
                            "INSERT INTO messages (conversation_id, role, content, agent_id, created_at) "
                            "VALUES (?, 'assistant', ?, ?, ?)",
                            (conversation_id, full_response, agent_id_final, now_iso()),
                        )
                        await db.commit()
                except Exception:  # noqa: BLE001
                    logger.exception("Failed to persist partial assistant response")
            yield _sse({"type": "error", "message": str(exc)})

    return StreamingResponse(
        event_generator(), media_type="text/event-stream", headers=_SSE_HEADERS
    )
