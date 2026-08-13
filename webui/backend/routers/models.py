"""Model provider management endpoints.

Allows admins to configure multiple OpenAI-compatible model providers,
refresh their model lists, set a default model, and aggregate all enabled
models for the frontend.
"""
import logging
from typing import List, Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException

from auth import get_current_user
from config import (
    HERMES_API_URL,
    HERMES_API_KEY,
    HERMES_MODEL,
    HERMES_AGENT_NAME,
    GPUSTACK_API_BASE,
    GPUSTACK_API_KEY,
)
from database import connect, now_iso
from models import (
    ModelProviderCreate,
    ModelProviderOut,
    ModelProviderUpdate,
    ProviderModelOut,
    SetDefaultModelRequest,
)
from services import model_service

router = APIRouter()
logger = logging.getLogger(__name__)

_DEFAULT_MODEL_KEY = "default_model_ref"
_BUILTIN_PROVIDER_ID = "hermes"
_GPUSTACK_PROVIDER_ID = "gpustack"


def _fetch_hermes_models_sync() -> List[dict]:
    """Fetch the model list exposed by the Hermes Agent gateway.

    The Hermes gateway proxies a single ``hermes-agent`` model that handles
    tool routing internally; it does NOT expose the underlying GPUStack model
    ids. We therefore list exactly that one model.
    """
    base = HERMES_API_URL.rstrip("/")
    key = HERMES_API_KEY
    try:
        with httpx.Client(timeout=8.0) as client:
            headers = {"Authorization": f"Bearer {key}"} if key else {}
            resp = client.get(f"{base}/models", headers=headers)
            resp.raise_for_status()
            payload = resp.json()
            ids = [m.get("id") for m in payload.get("data", []) if m.get("id")]
            if ids:
                return [{"id": i, "name": i} for i in ids]
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to fetch Hermes models: %s", exc)
    # Fallback to the configured default.
    return [{"id": HERMES_MODEL, "name": HERMES_AGENT_NAME}]


def _fetch_gpustack_models_sync() -> List[dict]:
    """Fetch chat models from the configured GPUStack endpoint (OpenAI-compatible)."""
    if not GPUSTACK_API_KEY:
        return []
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.get(
                f"{GPUSTACK_API_BASE.rstrip('/')}/models",
                headers={"Authorization": f"Bearer {GPUSTACK_API_KEY}"},
            )
            resp.raise_for_status()
            payload = resp.json()
            skip = {"bge-reranker-v2-m3", "Qwen3-Embedding-4B"}
            return [
                {"id": m["id"], "name": m["id"]}
                for m in payload.get("data", [])
                if m.get("id") and m["id"] not in skip
            ]
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to fetch GPUStack models: %s", exc)
        return []


async def _ensure_gpustack_provider():
    """Create a GPUStack provider (as an OpenAI-compatible provider) if enabled and missing."""
    if not GPUSTACK_API_KEY:
        return
    async with connect() as db:
        cursor = await db.execute(
            "SELECT id FROM model_providers WHERE id = ?", (_GPUSTACK_PROVIDER_ID,)
        )
        row = await cursor.fetchone()
        await cursor.close()
        if row:
            return
        ts = now_iso()
        await db.execute(
            "INSERT INTO model_providers (id, name, api_base, api_key, provider_type, "
            "is_enabled, is_builtin, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                _GPUSTACK_PROVIDER_ID,
                "GPUStack",
                GPUSTACK_API_BASE.rstrip("/"),
                GPUSTACK_API_KEY,
                "openai",
                1,
                1,
                ts,
                ts,
            ),
        )
        await db.commit()


def _row_to_provider(row) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "api_base": row["api_base"],
        "api_key": row["api_key"],
        "provider_type": row["provider_type"],
        "is_enabled": bool(row["is_enabled"]),
        "is_builtin": bool(row["is_builtin"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


async def _ensure_builtin_provider():
    """Create the built-in Hermes provider if it does not exist."""
    async with connect() as db:
        cursor = await db.execute(
            "SELECT id FROM model_providers WHERE id = ?", (_BUILTIN_PROVIDER_ID,)
        )
        row = await cursor.fetchone()
        await cursor.close()
        if not row:
            ts = now_iso()
            await db.execute(
                "INSERT INTO model_providers (id, name, api_base, api_key, provider_type, "
                "is_enabled, is_builtin, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (_BUILTIN_PROVIDER_ID, "Hermes Agent", HERMES_API_URL, HERMES_API_KEY or "", "hermes", 1, 1, ts, ts),
            )
            await db.commit()
    # Also ensure the GPUStack provider exists when configured.
    await _ensure_gpustack_provider()


async def _get_provider(db, provider_id: str) -> Optional[dict]:
    cursor = await db.execute(
        "SELECT * FROM model_providers WHERE id = ?", (provider_id,)
    )
    row = await cursor.fetchone()
    await cursor.close()
    return _row_to_provider(row) if row else None


async def _list_models_for_provider(provider: dict) -> List[dict]:
    """Return enabled models for a provider, refreshing from remote if empty."""
    async with connect() as db:
        cursor = await db.execute(
            "SELECT model_id, name, is_enabled FROM provider_models "
            "WHERE provider_id = ? AND is_enabled = 1",
            (provider["id"],),
        )
        rows = await cursor.fetchall()
        await cursor.close()
        if rows:
            return [{"id": r["model_id"], "name": r["name"]} for r in rows]

    # No cached models: try to refresh from remote.
    if provider["provider_type"] == "hermes":
        models = _fetch_hermes_models_sync()
    elif provider["id"] == _GPUSTACK_PROVIDER_ID:
        models = _fetch_gpustack_models_sync()
    else:
        models = model_service.fetch_models_sync(
            provider["api_base"], provider["api_key"]
        )

    if models:
        async with connect() as db:
            ts = now_iso()
            for m in models:
                await db.execute(
                    "INSERT OR REPLACE INTO provider_models "
                    "(provider_id, model_id, name, is_enabled) VALUES (?, ?, ?, ?)",
                    (provider["id"], m["id"], m["name"], 1),
                )
            await db.execute(
                "UPDATE model_providers SET updated_at = ? WHERE id = ?",
                (ts, provider["id"]),
            )
            await db.commit()
    return models


@router.on_event("startup")
async def _on_startup():
    """Seed built-in providers and pre-fetch their model lists."""
    await _ensure_builtin_provider()
    # Pre-populate model caches so the UI has data immediately.
    providers = await list_providers()
    for p in providers:
        try:
            await _list_models_for_provider(p)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Startup model prefetch failed for %s: %s", p["id"], exc)


@router.get("/model-providers", response_model=List[ModelProviderOut])
async def list_providers():
    """List all configured model providers (including the built-in one)."""
    await _ensure_builtin_provider()
    async with connect() as db:
        cursor = await db.execute(
            "SELECT * FROM model_providers ORDER BY is_builtin DESC, created_at ASC"
        )
        rows = await cursor.fetchall()
        await cursor.close()
        return [_row_to_provider(r) for r in rows]


@router.post("/model-providers", response_model=ModelProviderOut)
async def create_provider(body: ModelProviderCreate):
    """Add a new model provider."""
    if body.id == _BUILTIN_PROVIDER_ID:
        raise HTTPException(status_code=400, detail="Reserved provider id")
    if body.provider_type not in {"openai", "hermes"}:
        raise HTTPException(status_code=400, detail="provider_type must be 'openai' or 'hermes'")

    ts = now_iso()
    async with connect() as db:
        try:
            await db.execute(
                "INSERT INTO model_providers (id, name, api_base, api_key, provider_type, "
                "is_enabled, is_builtin, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    body.id,
                    body.name,
                    body.api_base.rstrip("/"),
                    body.api_key or "",
                    body.provider_type,
                    1 if body.is_enabled else 0,
                    0,
                    ts,
                    ts,
                ),
            )
            await db.commit()
        except Exception as exc:  # noqa: BLE001
            logger.warning("Failed to create provider: %s", exc)
            raise HTTPException(status_code=409, detail="Provider id already exists") from exc

        provider = await _get_provider(db, body.id)
        if not provider:
            raise HTTPException(status_code=500, detail="Failed to create provider")

    # Best-effort initial refresh.
    try:
        await _list_models_for_provider(provider)
    except Exception:  # noqa: BLE001
        logger.exception("Initial model refresh failed for %s", body.id)

    return provider


@router.get("/model-providers/{provider_id}", response_model=ModelProviderOut)
async def get_provider(provider_id: str):
    """Get a single provider by id."""
    async with connect() as db:
        provider = await _get_provider(db, provider_id)
    if not provider:
        raise HTTPException(status_code=404, detail="Provider not found")
    return provider


@router.put("/model-providers/{provider_id}", response_model=ModelProviderOut)
async def update_provider(provider_id: str, body: ModelProviderUpdate):
    """Update a provider. Built-in provider fields are restricted."""
    async with connect() as db:
        provider = await _get_provider(db, provider_id)
        if not provider:
            raise HTTPException(status_code=404, detail="Provider not found")

        if provider["is_builtin"]:
            if body.provider_type is not None or body.api_base is not None:
                raise HTTPException(
                    status_code=400, detail="Cannot change type or base URL of built-in provider"
                )

        fields = []
        values = []
        if body.name is not None:
            fields.append("name = ?")
            values.append(body.name)
        if body.api_base is not None:
            fields.append("api_base = ?")
            values.append(body.api_base.rstrip("/"))
        if body.api_key is not None:
            fields.append("api_key = ?")
            values.append(body.api_key)
        if body.provider_type is not None:
            if body.provider_type not in {"openai", "hermes"}:
                raise HTTPException(status_code=400, detail="provider_type must be 'openai' or 'hermes'")
            fields.append("provider_type = ?")
            values.append(body.provider_type)
        if body.is_enabled is not None:
            fields.append("is_enabled = ?")
            values.append(1 if body.is_enabled else 0)

        if not fields:
            return provider

        values.append(now_iso())
        values.append(provider_id)
        await db.execute(
            f"UPDATE model_providers SET {', '.join(fields)}, updated_at = ? WHERE id = ?",
            values,
        )
        await db.commit()
        provider = await _get_provider(db, provider_id)
        return provider


@router.delete("/model-providers/{provider_id}")
async def delete_provider(provider_id: str):
    """Delete a provider and its cached models. Built-in providers cannot be deleted."""
    if provider_id in (_BUILTIN_PROVIDER_ID, _GPUSTACK_PROVIDER_ID):
        raise HTTPException(status_code=400, detail="Cannot delete built-in provider")
    async with connect() as db:
        cursor = await db.execute("DELETE FROM model_providers WHERE id = ?", (provider_id,))
        await db.commit()
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Provider not found")
    return {"ok": True}


@router.post("/model-providers/{provider_id}/refresh")
async def refresh_provider_models(provider_id: str):
    """Refresh the cached model list for a provider from its remote endpoint."""
    async with connect() as db:
        provider = await _get_provider(db, provider_id)
        if not provider:
            raise HTTPException(status_code=404, detail="Provider not found")

    if provider["provider_type"] == "hermes":
        models = _fetch_hermes_models_sync()
    elif provider_id == _GPUSTACK_PROVIDER_ID:
        models = _fetch_gpustack_models_sync()
    else:
        models = model_service.fetch_models_sync(
            provider["api_base"], provider["api_key"]
        )

    async with connect() as db:
        await db.execute("DELETE FROM provider_models WHERE provider_id = ?", (provider_id,))
        for m in models:
            await db.execute(
                "INSERT INTO provider_models (provider_id, model_id, name, is_enabled) "
                "VALUES (?, ?, ?, ?)",
                (provider_id, m["id"], m["name"], 1),
            )
        await db.execute(
            "UPDATE model_providers SET updated_at = ? WHERE id = ?",
            (now_iso(), provider_id),
        )
        await db.commit()

    return {
        "provider_id": provider_id,
        "models": models,
    }


@router.get("/models", response_model=List[ProviderModelOut])
async def list_models():
    """Aggregate all enabled models from all enabled providers.

    Each model is returned as a ``provider_id:model_id`` reference so the
    frontend can switch providers while keeping the original model id.
    """
    await _ensure_builtin_provider()
    async with connect() as db:
        cursor = await db.execute(
            "SELECT p.id AS provider_id, p.name AS provider_name, p.provider_type, "
            "p.api_base, p.api_key, m.model_id, m.name, m.is_enabled "
            "FROM model_providers p "
            "LEFT JOIN provider_models m ON p.id = m.provider_id "
            "WHERE p.is_enabled = 1 AND (m.is_enabled IS NULL OR m.is_enabled = 1) "
            "ORDER BY p.is_builtin DESC, p.created_at ASC, m.name ASC"
        )
        rows = await cursor.fetchall()
        await cursor.close()

    # If the built-in Hermes provider has no cached models, fall back to the
    # Hermes gateway's own model list (NOT GPUStack - the gateway proxies only
    # its own ``hermes-agent`` model).
    built_in_models = [r for r in rows if r["provider_id"] == _BUILTIN_PROVIDER_ID]
    if not built_in_models:
        hermes_models = _fetch_hermes_models_sync()
        for m in hermes_models:
            built_in_models.append({
                "provider_id": _BUILTIN_PROVIDER_ID,
                "provider_name": "Hermes Agent",
                "provider_type": "hermes",
                "api_base": HERMES_API_URL,
                "api_key": HERMES_API_KEY or "",
                "model_id": m["id"],
                "name": m["name"],
                "is_enabled": 1,
            })

    # Same fallback for the GPUStack built-in provider.
    gpustack_models = [r for r in rows if r["provider_id"] == _GPUSTACK_PROVIDER_ID]
    if not gpustack_models and GPUSTACK_API_KEY:
        for m in _fetch_gpustack_models_sync():
            gpustack_models.append({
                "provider_id": _GPUSTACK_PROVIDER_ID,
                "provider_name": "GPUStack",
                "provider_type": "openai",
                "api_base": GPUSTACK_API_BASE,
                "api_key": GPUSTACK_API_KEY,
                "model_id": m["id"],
                "name": m["name"],
                "is_enabled": 1,
            })

    result = []
    seen = set()
    for r in rows + built_in_models + gpustack_models:
        if not r["model_id"]:
            continue
        ref = f"{r['provider_id']}:{r['model_id']}"
        if ref in seen:
            continue
        seen.add(ref)
        result.append({
            "id": ref,
            "provider_id": r["provider_id"],
            "provider_name": r["provider_name"],
            "model_id": r["model_id"],
            "name": r["name"],
            "is_enabled": bool(r["is_enabled"]),
        })
    return result


@router.get("/model-defaults")
async def get_default_model():
    """Return the currently configured default model reference."""
    async with connect() as db:
        cursor = await db.execute(
            "SELECT value FROM settings WHERE key = ?", (_DEFAULT_MODEL_KEY,)
        )
        row = await cursor.fetchone()
        await cursor.close()
    ref = row["value"] if row else None
    if not ref:
        # Fall back to the Hermes default model.
        ref = f"{_BUILTIN_PROVIDER_ID}:{HERMES_MODEL}"
    return {"default_model_ref": ref}


@router.post("/model-defaults")
async def set_default_model(body: SetDefaultModelRequest):
    """Set the default model reference."""
    async with connect() as db:
        if body.model_ref:
            await db.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (_DEFAULT_MODEL_KEY, body.model_ref),
            )
        else:
            await db.execute("DELETE FROM settings WHERE key = ?", (_DEFAULT_MODEL_KEY,))
        await db.commit()
    return {"default_model_ref": body.model_ref or f"{_BUILTIN_PROVIDER_ID}:{HERMES_MODEL}"}


async def resolve_model_ref(model_ref: Optional[str]) -> tuple[str, str, dict]:
    """Resolve a ``provider_id:model_id`` reference into provider + model id.

    Returns ``(provider_id, raw_model_id, provider_row_dict)``.
    Falls back to the built-in Hermes provider/model when the reference is
    missing or malformed.
    """
    if model_ref and ":" in model_ref:
        provider_id, raw_model_id = model_ref.split(":", 1)
    else:
        provider_id, raw_model_id = _BUILTIN_PROVIDER_ID, model_ref or HERMES_MODEL

    async with connect() as db:
        provider = await _get_provider(db, provider_id)

    if not provider or not provider["is_enabled"]:
        # Unknown/disabled provider: fall back to Hermes with the raw id.
        async with connect() as db:
            provider = await _get_provider(db, _BUILTIN_PROVIDER_ID)
        return _BUILTIN_PROVIDER_ID, raw_model_id or HERMES_MODEL, provider

    return provider_id, raw_model_id, provider
