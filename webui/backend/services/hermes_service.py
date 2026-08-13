"""Hermes Agent API client (OpenAI-compatible).

Streams chat completions from the Hermes Agent API server and yields
text content chunks parsed from the OpenAI Server-Sent-Events format.
"""
import json
import logging
from typing import AsyncGenerator, List, Optional

import httpx

from config import HERMES_API_KEY, HERMES_API_URL, HERMES_MODEL

logger = logging.getLogger(__name__)

# Streaming responses can take a while (agent uses tools / computer use),
# so disable the overall read timeout while keeping a connect timeout.
_TIMEOUT = httpx.Timeout(300.0, connect=10.0)


async def stream_chat(
    messages: List[dict],
    model: str = HERMES_MODEL,
    api_key: Optional[str] = HERMES_API_KEY,
    api_url: str = HERMES_API_URL,
) -> AsyncGenerator[str, None]:
    """Stream a chat completion from the Hermes Agent API.

    Args:
        messages: OpenAI-style message list (role/content).
        model: Model identifier (default ``hermes-agent``).
        api_key: Bearer token. Sent only when non-empty.
        api_url: Base URL ending in ``/v1``.

    Yields:
        str: Incremental content chunks from ``choices[0].delta.content``.
    """
    base = api_url.rstrip("/")
    url = f"{base}/chat/completions"

    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    payload = {
        "model": model,
        "messages": messages,
        "stream": True,
    }

    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        async with client.stream(
            "POST", url, json=payload, headers=headers
        ) as response:
            if response.status_code != 200:
                body = await response.aread()
                detail = body.decode("utf-8", errors="replace")
                logger.error("Hermes API error %s: %s", response.status_code, detail)
                raise RuntimeError(
                    f"Hermes API returned {response.status_code}: {detail[:500]}"
                )

            async for line in response.aiter_lines():
                if not line:
                    continue
                # Lines may or may not include the "data: " prefix.
                if line.startswith("data: "):
                    data = line[len("data: "):]
                elif line.startswith("data:"):
                    data = line[len("data:"):].lstrip()
                else:
                    continue

                data = data.strip()
                if not data:
                    continue
                if data == "[DONE]":
                    break

                try:
                    chunk = json.loads(data)
                except json.JSONDecodeError:
                    logger.debug("Skipping non-JSON SSE line: %s", data)
                    continue

                choices = chunk.get("choices") or []
                if not choices:
                    continue
                delta = choices[0].get("delta") or {}
                content = delta.get("content")
                if content:
                    yield content
