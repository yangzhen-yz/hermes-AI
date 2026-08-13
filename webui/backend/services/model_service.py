"""Generic OpenAI-compatible model provider client.

Used for providers that are not routed through the Hermes Agent gateway
(e.g. direct DeepSeek, OpenAI, or other OpenAI-compatible endpoints).
"""
import json
import logging
from typing import AsyncGenerator, List, Optional

import httpx

logger = logging.getLogger(__name__)

# Long timeout for streaming agent-like responses.
_TIMEOUT = httpx.Timeout(300.0, connect=10.0)

# Models that are never useful for general chat / agent tasks.
_NON_CHAT_IDS = {
    "bge-reranker-v2-m3",
    "Qwen3-Embedding-4B",
}


def _headers(api_key: Optional[str]) -> dict:
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    return headers


def fetch_models_sync(api_base: str, api_key: Optional[str]) -> List[dict]:
    """Fetch available models from an OpenAI-compatible /models endpoint."""
    base = api_base.rstrip("/")
    url = f"{base}/models"
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.get(url, headers=_headers(api_key))
            resp.raise_for_status()
            payload = resp.json()
            models = []
            for item in payload.get("data", []):
                model_id = item.get("id") or ""
                if model_id in _NON_CHAT_IDS:
                    continue
                models.append({
                    "id": model_id,
                    "name": item.get("id") or model_id,
                })
            return models
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to fetch models from %s: %s", url, exc)
        return []


async def stream_chat(
    messages: List[dict],
    model: str,
    api_base: str,
    api_key: Optional[str],
) -> AsyncGenerator[str, None]:
    """Stream chat completions from an OpenAI-compatible endpoint."""
    base = api_base.rstrip("/")
    url = f"{base}/chat/completions"

    payload = {
        "model": model,
        "messages": messages,
        "stream": True,
    }

    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        async with client.stream(
            "POST", url, json=payload, headers=_headers(api_key)
        ) as response:
            if response.status_code != 200:
                body = await response.aread()
                detail = body.decode("utf-8", errors="replace")
                logger.error("Model provider error %s: %s", response.status_code, detail)
                raise RuntimeError(
                    f"Model provider returned {response.status_code}: {detail[:500]}"
                )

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
