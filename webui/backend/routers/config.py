"""Application configuration endpoint.

Exposes static UI configuration (title, subtitle, models, quick actions)
so the frontend can render without hardcoding values. The list of chat
models is fetched from the underlying GPUStack endpoint when credentials
are available, with a fallback to the hard-coded ``AVAILABLE_MODELS`` env
variable or a single-model default.
"""
import logging
from typing import List, Optional

import httpx
from fastapi import APIRouter

from config import (
    APP_SUBTITLE,
    APP_TITLE,
    AVAILABLE_MODELS,
    GPUSTACK_API_BASE,
    GPUSTACK_API_KEY,
    HERMES_AGENT_DESC,
    HERMES_AGENT_NAME,
    HERMES_MODEL,
    QUICK_ACTIONS,
)

router = APIRouter()
logger = logging.getLogger(__name__)


# Models that are never useful for general chat / agent tasks.
_NON_CHAT_IDS = {
    "bge-reranker-v2-m3",
    "Qwen3-Embedding-4B",
}


def _parse_env_models() -> Optional[List[dict]]:
    """Parse AVAILABLE_MODELS=id:name,id:name into a list of model dicts."""
    if not AVAILABLE_MODELS.strip():
        return None
    models = []
    for part in AVAILABLE_MODELS.split(","):
        part = part.strip()
        if not part:
            continue
        if ":" in part:
            model_id, name = part.split(":", 1)
        else:
            model_id = name = part
        models.append({"id": model_id.strip(), "name": name.strip()})
    return models or None


def _filter_chat_models(data: list) -> List[dict]:
    """Keep only chat-suitable models returned by GPUStack."""
    chat_models = []
    for item in data:
        model_id = item.get("id") or ""
        if model_id in _NON_CHAT_IDS:
            continue
        chat_models.append({
            "id": model_id,
            "name": item.get("id") or model_id,
        })
    return chat_models


def _fetch_models_sync() -> List[dict]:
    """Best-effort synchronous lookup of GPUStack models.

    Called at startup/config time; failures fall back to defaults so a
    missing GPUStack credential never breaks the UI.
    """
    if AVAILABLE_MODELS.strip():
        parsed = _parse_env_models()
        if parsed:
            return parsed

    if not GPUSTACK_API_KEY:
        return [{"id": HERMES_MODEL, "name": HERMES_AGENT_NAME}]

    try:
        base = GPUSTACK_API_BASE.rstrip("/")
        headers = {"Authorization": f"Bearer {GPUSTACK_API_KEY}"}
        with httpx.Client(timeout=10.0) as client:
            resp = client.get(f"{base}/models", headers=headers)
            resp.raise_for_status()
            payload = resp.json()
            chat_models = _filter_chat_models(payload.get("data", []))
            if chat_models:
                return chat_models
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to fetch models from GPUStack: %s", exc)

    return [{"id": HERMES_MODEL, "name": HERMES_AGENT_NAME}]


# Resolve once at import time. GPUStack model lists rarely change minute-to-minute;
# the frontend can refresh the page to get an updated list.
_MODELS = _fetch_models_sync()


@router.get("/config")
async def get_config():
    """Return frontend application configuration."""
    return {
        "title": APP_TITLE,
        "subtitle": APP_SUBTITLE,
        "models": _MODELS,
        "agents_default": "hermes",
        "quick_actions": QUICK_ACTIONS,
    }
