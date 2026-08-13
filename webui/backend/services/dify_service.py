"""Dify API client.

Streams chat responses from a published Dify application via its
``/chat-messages`` endpoint and yields parsed events.
"""
import json
import logging
from typing import AsyncGenerator, Optional

import httpx

from config import DIFY_API_BASE, DIFY_API_KEY, DIFY_USER

logger = logging.getLogger(__name__)

_TIMEOUT = httpx.Timeout(300.0, connect=10.0)


async def stream_chat(
    query: str,
    user: str = DIFY_USER,
    conversation_id: Optional[str] = None,
    api_key: str = DIFY_API_KEY,
    api_base: str = DIFY_API_BASE,
) -> AsyncGenerator[dict, None]:
    """Stream a chat response from a Dify application.

    Args:
        query: The user's question.
        user: End-user identifier required by Dify.
        conversation_id: Optional Dify conversation id to continue a thread.
        api_key: The Dify app API key (``app-...``).
        api_base: Dify API base URL (ending in ``/v1``).

    Yields:
        dict: Events with one of these shapes:
            ``{"type": "content", "content": "..."}``
            ``{"type": "conversation_id", "conversation_id": "..."}``
            ``{"type": "error", "message": "..."}``
            ``{"type": "done"}``
    """
    base = api_base.rstrip("/")
    url = f"{base}/chat-messages"

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    payload = {
        "query": query,
        "user": user,
        "inputs": {},
        "response_mode": "streaming",
    }
    if conversation_id:
        payload["conversation_id"] = conversation_id

    yielded_conversation_id: Optional[str] = None

    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        async with client.stream(
            "POST", url, json=payload, headers=headers
        ) as response:
            if response.status_code != 200:
                body = await response.aread()
                detail = body.decode("utf-8", errors="replace")
                logger.error("Dify API error %s: %s", response.status_code, detail)
                yield {
                    "type": "error",
                    "message": f"Dify API returned {response.status_code}: {detail[:500]}",
                }
                return

            async for line in response.aiter_lines():
                if not line:
                    continue
                if line.startswith("data: "):
                    data = line[len("data: "):]
                elif line.startswith("data:"):
                    data = line[len("data:"):].lstrip()
                else:
                    continue

                data = data.strip()
                if not data:
                    continue

                try:
                    chunk = json.loads(data)
                except json.JSONDecodeError:
                    logger.debug("Skipping non-JSON Dify SSE line: %s", data)
                    continue

                event = chunk.get("event")

                if event == "message":
                    answer = chunk.get("answer", "")
                    if answer:
                        yield {"type": "content", "content": answer}
                    cid = chunk.get("conversation_id")
                    if cid and not yielded_conversation_id:
                        yielded_conversation_id = cid
                        yield {"type": "conversation_id", "conversation_id": cid}

                elif event == "agent_message":
                    # Dify agent-mode incremental text
                    answer = chunk.get("answer", "")
                    if answer:
                        yield {"type": "content", "content": answer}
                    cid = chunk.get("conversation_id")
                    if cid and not yielded_conversation_id:
                        yielded_conversation_id = cid
                        yield {"type": "conversation_id", "conversation_id": cid}

                elif event == "message_end" or event == "agent_message_end":
                    cid = chunk.get("conversation_id")
                    if cid and not yielded_conversation_id:
                        yield {"type": "conversation_id", "conversation_id": cid}
                    yield {"type": "done"}

                elif event == "error":
                    yield {
                        "type": "error",
                        "message": chunk.get("message") or chunk.get("msg") or "Dify error",
                    }

                elif event == "ping":
                    # Keepalive; ignore.
                    continue
