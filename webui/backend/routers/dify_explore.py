"""Dify agent exploration endpoints.

Lists agents that are published in the connected Dify instance and proxies
chat conversations to them. Dify API tokens are resolved server-side from the
Dify Postgres ``api_tokens`` table so they never leave the backend.
"""
import json
import logging
import re
from datetime import datetime
from typing import Optional

import anyio
import httpx
import psycopg2
import pypinyin
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from auth import get_current_user
from config import (
    DIFY_API_BASE,
    DIFY_DB_HOST,
    DIFY_DB_NAME,
    DIFY_DB_PASSWORD,
    DIFY_DB_PORT,
    DIFY_DB_USER,
    DIFY_USER,
    GPUSTACK_API_KEY,
)

# PMF database config (same schema as im_user / im_group_member).
PMF_DB_HOST = "10.203.4.10"
PMF_DB_PORT = 15432
PMF_DB_NAME = "pmf"
PMF_DB_USER = "yth"
PMF_DB_PASSWORD = "A9TiBqqOQ"

logger = logging.getLogger("hermes.backend.dify")

router = APIRouter(dependencies=[Depends(get_current_user)])

# Default password hash reused from existing agent accounts in PMF.
DEFAULT_AGENT_PASSWORD = (
    "$2a$10$V7PgRYbpFVnbImCZEvca3.ApyJqOiWe5ZOwB8GYehjPt1BvCqK5CS"
)


def _pmf_conn():
    return psycopg2.connect(
        host=PMF_DB_HOST,
        port=PMF_DB_PORT,
        user=PMF_DB_USER,
        password=PMF_DB_PASSWORD,
        dbname=PMF_DB_NAME,
        connect_timeout=5,
    )


def _to_user_name(nick_name: str) -> str:
    """Generate a short pinyin-initial login name from Chinese nick name."""
    cleaned = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff]", "", nick_name or "")
    if not cleaned:
        return "AGENT"
    # If there is any Chinese, take first letter of each character's pinyin.
    if any("\u4e00" <= ch <= "\u9fff" for ch in cleaned):
        initials = pypinyin.lazy_pinyin(
            cleaned, style=pypinyin.Style.FIRST_LETTER
        )
        return "".join(initials).upper()[:10] or "AGENT"
    return cleaned[:10].upper()

# Modes that accept a chat-style conversation (text in / text out).
_CHAT_MODES = ("agent-chat", "advanced-chat", "chat", "completion")

# A short human-readable description per Dify mode.
_MODE_LABEL = {
    "agent-chat": "智能体对话",
    "advanced-chat": "对话型应用",
    "chat": "基础对话",
    "completion": "文本生成",
    "workflow": "工作流",
}


def _pg_conn():
    return psycopg2.connect(
        host=DIFY_DB_HOST,
        port=DIFY_DB_PORT,
        user=DIFY_DB_USER,
        password=DIFY_DB_PASSWORD,
        dbname=DIFY_DB_NAME,
        connect_timeout=5,
    )


def _fetch_agents_sync() -> list[dict]:
    """Synchronous: read chat-capable published Dify apps + their tokens."""
    conn = _pg_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT a.id, a.name, a.mode, a.status, ak.token,
                   m.opening_statement,
                   m.suggested_questions,
                   wf.opening_statement AS wf_opening,
                   wf.suggested_questions AS wf_suggested,
                   COALESCE(
                       (SELECT array_agg(t.name ORDER BY t.name)
                        FROM tag_bindings tb
                        JOIN tags t ON t.id = tb.tag_id
                        WHERE tb.target_id = a.id),
                       ARRAY[]::varchar[]
                   ) AS tags
            FROM apps a
            JOIN api_tokens ak ON ak.app_id = a.id AND ak.type = 'app'
            LEFT JOIN app_model_configs m ON a.app_model_config_id = m.id
            LEFT JOIN LATERAL (
                SELECT
                    (features::jsonb->>'opening_statement') AS opening_statement,
                    (features::jsonb->'suggested_questions') AS suggested_questions
                FROM workflows
                WHERE id = a.workflow_id
                LIMIT 1
            ) wf ON true
            WHERE a.mode = ANY(%s)
            ORDER BY a.name ASC
            """,
            (list(_CHAT_MODES),),
        )
        rows = cur.fetchall()
        cur.close()

        def _normalize_suggested(value):
            # Value may come as a JSON string, a psycopg2 list, or a JSONB array.
            if value is None:
                return []
            if isinstance(value, str):
                try:
                    value = json.loads(value)
                except (json.JSONDecodeError, TypeError):
                    return []
            if isinstance(value, list):
                return [str(q) for q in value if q is not None]
            return []

        agents = []
        seen = set()
        for (
            app_id,
            name,
            mode,
            status,
            token,
            cfg_opening,
            cfg_suggested,
            wf_opening,
            wf_suggested,
            tags,
        ) in rows:
            if app_id in seen:
                continue
            seen.add(app_id)
            # tag_bindings.tags comes back as a Postgres text[] (or empty list).
            tag_list = [str(t) for t in (tags or []) if t]
            # Workflow/chatflow apps store opening/suggested in workflows.features;
            # older chat apps store them in app_model_configs. Use whichever is present.
            opening = (cfg_opening or "").strip() or (wf_opening or "").strip()
            suggested = _normalize_suggested(cfg_suggested) or _normalize_suggested(
                wf_suggested
            )
            agents.append(
                {
                    "id": app_id,
                    "name": name,
                    "mode": mode,
                    "mode_label": _MODE_LABEL.get(mode, mode),
                    "status": status,
                    "opening_statement": opening,
                    "suggested_questions": suggested,
                    "tags": tag_list,
                    "has_tag": bool(tag_list),
                    "_token": token,  # internal only, never serialized to client
                }
            )
        return agents
    finally:
        conn.close()


def _fetch_token_sync(app_id: str) -> Optional[str]:
    conn = _pg_conn()
    try:
        cur = conn.cursor()
        try:
            cur.execute(
                "SELECT token FROM api_tokens WHERE app_id = %s AND type = 'app' LIMIT 1",
                (app_id,),
            )
        except psycopg2.Error:
            # Invalid UUID or other DB error -> treat as "no token".
            cur.close()
            return None
        row = cur.fetchone()
        cur.close()
        return row[0] if row else None
    finally:
        conn.close()


def _fetch_app_name_sync(app_id: str) -> Optional[str]:
    """Best-effort lookup of a Dify app's display name (used as a fallback key)."""
    conn = _pg_conn()
    try:
        cur = conn.cursor()
        try:
            cur.execute("SELECT name FROM apps WHERE id = %s LIMIT 1", (app_id,))
        except psycopg2.Error:
            cur.close()
            return None
        row = cur.fetchone()
        cur.close()
        return row[0] if row else None
    finally:
        conn.close()


class DifyChatRequest(BaseModel):
    app_id: str
    query: str
    user: Optional[str] = None
    conversation_id: Optional[str] = None
    inputs: Optional[dict] = None


class JoinGroupRequest(BaseModel):
    nick_name: str = Field(..., min_length=1, max_length=100, description="显示在群里的中文名称")
    group_id: int = Field(default=6, ge=1, description="目标群聊 ID")
    user_name: Optional[str] = Field(default=None, max_length=20, description="登录账号，不填则自动生成")
    user_type: int = Field(default=1, ge=0, le=9, description="im_group_member.user_type：0普通用户 1分析智能体 2诊断智能体 3研判智能体 4制作智能体")
    im_user_type: int = Field(default=2, ge=0, le=9, description="im_user.type：0普通用户 1真人 2智能体 4制作类智能体")
    user_area: str = Field(default="520000", max_length=20)


def _get_next_pmf_id(cur, table: str) -> int:
    cur.execute(f"SELECT COALESCE(MAX(id), 0) + 1 FROM {table}")
    return cur.fetchone()[0]


def _join_agent_to_group_sync(app_id: str, payload: JoinGroupRequest, token: str):
    """Synchronously insert/update PMF tables so the agent appears in the target group.

    Idempotency is based on the Dify app token stored in ``agent_authorization``:
    the same app token always maps to the same ``im_user`` row, and the same
    ``(group_id, user_id)`` always maps to the same ``im_group_member`` row.
    """
    conn = _pmf_conn()
    try:
        cur = conn.cursor()
        try:
            requested_user_name = (payload.user_name or "").strip().upper()
            generated_user_name = _to_user_name(payload.nick_name).upper()
            agent_auth = token
            now = datetime.now()

            # 1. Locate existing im_user by token (primary idempotency key).
            #    Fall back to nick_name match so that legacy rows written without
            #    an agent_authorization still get updated instead of duplicated.
            cur.execute(
                "SELECT id, user_name FROM im_user WHERE agent_authorization = %s LIMIT 1",
                (agent_auth,),
            )
            row = cur.fetchone()
            if not row:
                cur.execute(
                    "SELECT id, user_name FROM im_user WHERE nick_name = %s LIMIT 1",
                    (payload.nick_name,),
                )
                row = cur.fetchone()
            if row:
                user_id, existing_user_name = row
                is_new_user = False
                # Honor a manually supplied user_name; otherwise keep the existing one.
                user_name = requested_user_name or existing_user_name
                cur.execute(
                    "UPDATE im_user SET nick_name=%s, user_name=%s, type=%s, user_area=%s, agent_authorization=%s WHERE id=%s",
                    (
                        payload.nick_name,
                        user_name,
                        payload.im_user_type,
                        payload.user_area,
                        agent_auth,
                        user_id,
                    ),
                )
            else:
                # No existing agent by token -> generate a unique user_name.
                user_name = requested_user_name or generated_user_name
                base_user_name = user_name
                suffix = 1
                while True:
                    cur.execute("SELECT id FROM im_user WHERE user_name = %s", (user_name,))
                    if not cur.fetchone():
                        break
                    user_name = f"{base_user_name}{suffix}"
                    suffix += 1
                    if suffix > 1000:
                        raise HTTPException(status_code=409, detail="无法生成唯一登录账号")

                user_id = _get_next_pmf_id(cur, "im_user")
                cur.execute(
                    """
                    INSERT INTO im_user (
                        id, user_name, nick_name, head_image, head_image_thumb,
                        password, sex, is_banned, reason, signature, last_login_time,
                        created_time, type, user_area, agent_authorization
                    ) OVERRIDING SYSTEM VALUE VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        user_id,
                        user_name,
                        payload.nick_name,
                        "",
                        "",
                        DEFAULT_AGENT_PASSWORD,
                        None,
                        False,
                        None,
                        "",
                        now,
                        now,
                        payload.im_user_type,
                        payload.user_area,
                        agent_auth,
                    ),
                )
                is_new_user = True

            # 2. im_group_member (idempotent by group_id + agent_authorization).
            #    Query by the authoritative token first; this prevents duplicates
            #    when the same app was previously joined under a different user_id
            #    or nick_name.
            cur.execute(
                "SELECT id, user_id FROM im_group_member WHERE group_id=%s AND agent_authorization=%s LIMIT 1",
                (payload.group_id, agent_auth),
            )
            member_row = cur.fetchone()

            if not member_row:
                # Legacy fallback: match by group_id + user_id for rows created
                # before agent_authorization was populated.
                cur.execute(
                    "SELECT id FROM im_group_member WHERE group_id=%s AND user_id=%s LIMIT 1",
                    (payload.group_id, user_id),
                )
                member_row = cur.fetchone()

            if member_row:
                member_id = member_row[0]
                is_new_member = False
                # Make sure the membership row points to the canonical user_id.
                cur.execute(
                    "UPDATE im_group_member SET user_id=%s, user_nick_name=%s, user_type=%s, "
                    "user_area=%s, agent_authorization=%s WHERE id=%s",
                    (
                        user_id,
                        payload.nick_name,
                        payload.user_type,
                        payload.user_area,
                        agent_auth,
                        member_id,
                    ),
                )
            else:
                member_id = _get_next_pmf_id(cur, "im_group_member")
                cur.execute(
                    """
                    INSERT INTO im_group_member (
                        id, group_id, user_id, user_nick_name, remark_nick_name,
                        head_image, remark_group_name, is_dnd, quit, quit_time,
                        created_time, user_type, user_area, agent_authorization
                    ) OVERRIDING SYSTEM VALUE VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        member_id,
                        payload.group_id,
                        user_id,
                        payload.nick_name,
                        "",
                        "",
                        "",
                        False,
                        False,
                        None,
                        now,
                        payload.user_type,
                        payload.user_area,
                        agent_auth,
                    ),
                )
                is_new_member = True

            conn.commit()
            return {
                "user_id": user_id,
                "user_name": user_name,
                "member_id": member_id,
                "group_id": payload.group_id,
                "nick_name": payload.nick_name,
                "is_new_user": is_new_user,
                "is_new_member": is_new_member,
                "is_update": not (is_new_user and is_new_member),
                "message": (
                    "该智能体已在群中，信息已更新。"
                    if not is_new_member
                    else "已成功加入群聊。"
                ),
            }
        finally:
            cur.close()
    finally:
        conn.close()


@router.get("/api/dify/agents")
async def list_dify_agents():
    """List chat-capable published Dify agents (token hidden)."""
    agents = await anyio.to_thread.run_sync(_fetch_agents_sync)
    # Strip the internal token before returning to the client.
    public = [
        {
            "id": a["id"],
            "name": a["name"],
            "mode": a["mode"],
            "mode_label": a["mode_label"],
            "status": a["status"],
            "opening_statement": a.get("opening_statement", ""),
            "suggested_questions": a.get("suggested_questions", []),
            "tags": a.get("tags", []),
            "has_tag": a.get("has_tag", False),
        }
        for a in agents
    ]
    tag_index = sorted({t for a in agents for t in a.get("tags", [])})
    return {"agents": public, "total": len(public), "tag_index": tag_index}


@router.post("/api/dify/agents/{app_id}/join")
async def join_agent_to_group(app_id: str, payload: JoinGroupRequest):
    """Add a Dify agent to a PMF IM group so it shows up in the @ mention list.

    The Dify app token is resolved server-side and stored in the
    ``agent_authorization`` column. If the agent already exists in the group,
    its display name and authorization are updated instead.
    """
    token = await anyio.to_thread.run_sync(lambda: _fetch_token_sync(app_id))
    if not token:
        raise HTTPException(status_code=404, detail="未找到该智能体的 API 凭证")
    try:
        result = await anyio.to_thread.run_sync(
            lambda: _join_agent_to_group_sync(app_id, payload, token)
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Failed to join agent to PMF group")
        raise HTTPException(status_code=500, detail=f"写入 PMF 失败: {e}")
    return result


@router.get("/api/dify/agents/{app_id}/group/{group_id}/status")
async def get_agent_group_status(app_id: str, group_id: int):
    """Check whether a Dify agent already belongs to the given PMF IM group.

    The authoritative key is the Dify app token stored in the
    ``im_group_member.agent_authorization`` column. This avoids false negatives
    when the ``im_user`` row was created without (or with a different)
    ``agent_authorization`` value.
    """
    token = await anyio.to_thread.run_sync(lambda: _fetch_token_sync(app_id))
    if not token:
        raise HTTPException(status_code=404, detail="未找到该智能体的 API 凭证")

    conn = _pmf_conn()
    try:
        cur = conn.cursor()
        try:
            # Primary: query the membership table directly by agent_authorization.
            cur.execute(
                "SELECT id, user_id, user_nick_name FROM im_group_member "
                "WHERE group_id = %s AND agent_authorization = %s LIMIT 1",
                (group_id, token),
            )
            member_row = cur.fetchone()

            if member_row:
                member_id, user_id, user_nick_name = member_row
                # Pull user_name/nick_name from im_user for a consistent response.
                cur.execute(
                    "SELECT id, nick_name, user_name FROM im_user WHERE id = %s LIMIT 1",
                    (user_id,),
                )
                user_row = cur.fetchone()
                nick_name = user_row[1] if user_row else user_nick_name
                user_name = user_row[2] if user_row else None
                return {
                    "joined": True,
                    "group_id": group_id,
                    "member_id": member_id,
                    "user_id": user_id,
                    "user_name": user_name,
                    "nick_name": nick_name,
                    "message": f"该智能体已加入群 {group_id}",
                }

            # Fallback: legacy rows without agent_authorization in im_group_member.
            cur.execute(
                "SELECT id, nick_name, user_name FROM im_user WHERE agent_authorization = %s LIMIT 1",
                (token,),
            )
            row = cur.fetchone()
            if not row:
                app_name = await anyio.to_thread.run_sync(
                    lambda: _fetch_app_name_sync(app_id)
                )
                if app_name:
                    cur.execute(
                        "SELECT id, nick_name, user_name FROM im_user WHERE nick_name = %s OR nick_name = %s LIMIT 1",
                        (app_name, f"{app_name}智能体"),
                    )
                    row = cur.fetchone()

            if row:
                user_id, nick_name, user_name = row
                cur.execute(
                    "SELECT id FROM im_group_member WHERE group_id = %s AND user_id = %s LIMIT 1",
                    (group_id, user_id),
                )
                legacy_member = cur.fetchone()
                if legacy_member:
                    return {
                        "joined": True,
                        "group_id": group_id,
                        "user_id": user_id,
                        "user_name": user_name,
                        "nick_name": nick_name,
                        "message": f"该智能体已加入群 {group_id}",
                    }

            return {
                "joined": False,
                "group_id": group_id,
                "message": f"该智能体未加入群 {group_id}",
            }
        finally:
            cur.close()
    finally:
        conn.close()


@router.delete("/api/dify/agents/{app_id}/group/{group_id}")
async def leave_agent_from_group(app_id: str, group_id: int):
    """Remove a Dify agent from a PMF IM group.

    The membership row is located directly by ``agent_authorization`` in the
    ``im_group_member`` table, so removal works even when the linked
    ``im_user`` row lacks (or has a different) ``agent_authorization`` value.
    The ``im_user`` row is only removed when it no longer belongs to any group.
    """
    token = await anyio.to_thread.run_sync(lambda: _fetch_token_sync(app_id))
    if not token:
        raise HTTPException(status_code=404, detail="未找到该智能体的 API 凭证")

    conn = _pmf_conn()
    try:
        cur = conn.cursor()
        try:
            # Primary: delete directly from im_group_member by agent_authorization.
            cur.execute(
                "SELECT id, user_id, user_nick_name FROM im_group_member "
                "WHERE group_id = %s AND agent_authorization = %s LIMIT 1",
                (group_id, token),
            )
            member_row = cur.fetchone()

            if member_row:
                member_id, user_id, user_nick_name = member_row
                cur.execute(
                    "SELECT id, nick_name, user_name FROM im_user WHERE id = %s LIMIT 1",
                    (user_id,),
                )
                user_row = cur.fetchone()
                nick_name = user_row[1] if user_row else user_nick_name
                user_name = user_row[2] if user_row else None

                cur.execute("DELETE FROM im_group_member WHERE id = %s", (member_id,))
                # Clean up im_user if it no longer belongs to any group.
                cur.execute(
                    "SELECT 1 FROM im_group_member WHERE user_id=%s LIMIT 1",
                    (user_id,),
                )
                if not cur.fetchone():
                    cur.execute("DELETE FROM im_user WHERE id=%s", (user_id,))

                conn.commit()
                return {
                    "removed": True,
                    "member_id": member_id,
                    "user_id": user_id,
                    "user_name": user_name,
                    "nick_name": nick_name,
                    "group_id": group_id,
                    "message": "已将该智能体移出群聊。",
                }

            # Fallback: legacy rows without agent_authorization in im_group_member.
            cur.execute(
                "SELECT id, nick_name, user_name FROM im_user WHERE agent_authorization = %s LIMIT 1",
                (token,),
            )
            row = cur.fetchone()
            if not row:
                app_name = await anyio.to_thread.run_sync(
                    lambda: _fetch_app_name_sync(app_id)
                )
                if app_name:
                    cur.execute(
                        "SELECT id, nick_name, user_name FROM im_user WHERE nick_name = %s OR nick_name = %s LIMIT 1",
                        (app_name, f"{app_name}智能体"),
                    )
                    row = cur.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="该智能体尚未加入任何群聊")

            user_id, nick_name, user_name = row
            cur.execute(
                "SELECT id FROM im_group_member WHERE group_id=%s AND user_id=%s",
                (group_id, user_id),
            )
            legacy_member = cur.fetchone()
            if not legacy_member:
                return {
                    "removed": False,
                    "user_id": user_id,
                    "user_name": user_name,
                    "nick_name": nick_name,
                    "group_id": group_id,
                    "message": "该智能体本来就不在该群中，无需移除。",
                }

            cur.execute(
                "DELETE FROM im_group_member WHERE group_id=%s AND user_id=%s",
                (group_id, user_id),
            )
            cur.execute(
                "SELECT 1 FROM im_group_member WHERE user_id=%s LIMIT 1",
                (user_id,),
            )
            if not cur.fetchone():
                cur.execute("DELETE FROM im_user WHERE id=%s", (user_id,))

            conn.commit()
            return {
                "removed": True,
                "user_id": user_id,
                "user_name": user_name,
                "nick_name": nick_name,
                "group_id": group_id,
                "message": "已将该智能体移出群聊。",
            }
        finally:
            cur.close()
    finally:
        conn.close()


@router.post("/api/dify/chat")
async def dify_chat(req: DifyChatRequest):
    """Proxy a chat message to a Dify agent, streaming the reply as SSE.

    The client only knows ``app_id``; the server resolves the real API token
    from the Dify database and forwards the request to Dify's open API.
    """
    token = await anyio.to_thread.run_sync(lambda: _fetch_token_sync(req.app_id))
    if not token:
        return StreamingResponse(
            _error_stream("未找到该智能体的 API 凭证，可能未发布或未配置 API Key。"),
            media_type="text/event-stream",
        )

    dify_url = f"{DIFY_API_BASE.rstrip('/')}/chat-messages"
    payload = {
        "inputs": req.inputs or {},
        "query": req.query,
        "response_mode": "streaming",
        "user": req.user or DIFY_USER,
        "conversation_id": req.conversation_id or "",
    }

    async def event_generator():
        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                async with client.stream(
                    "POST",
                    dify_url,
                    json=payload,
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Content-Type": "application/json",
                    },
                ) as resp:
                    if resp.status_code != 200:
                        body = await resp.aread()
                        yield _sse(
                            {
                                "type": "error",
                                "message": f"Dify 返回错误 ({resp.status_code}): {body.decode('utf-8', 'replace')[:500]}",
                            }
                        )
                        return

                    async for line in resp.aiter_lines():
                        if not line:
                            continue
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if not data or data == "[DONE]":
                            continue
                        try:
                            parsed = json.loads(data)
                        except json.JSONDecodeError:
                            continue

                        event = parsed.get("event")
                        # Dify streaming event types.
                        if event in ("agent_message", "message", "answer"):
                            yield _sse(
                                {"type": "chunk", "content": parsed.get("answer", "")}
                            )
                        elif event == "message_end":
                            yield _sse(
                                {
                                    "type": "done",
                                    "conversation_id": parsed.get("conversation_id"),
                                    "metadata": parsed.get("metadata"),
                                }
                            )
                            return
                        elif event == "error":
                            yield _sse(
                                {
                                    "type": "error",
                                    "message": parsed.get("message", "Dify 流式错误"),
                                }
                            )
                            return
                        # Other events (e.g. message_file, node_finished) are ignored.
        except Exception as e:  # noqa: BLE001
            logger.exception("Dify chat proxy failed")
            yield _sse({"type": "error", "message": f"代理请求失败: {e}"})

    return StreamingResponse(event_generator(), media_type="text/event-stream")


def _sse(obj: dict) -> str:
    return f"data: {json.dumps(obj, ensure_ascii=False)}\n\n"


async def _error_stream(message: str):
    yield _sse({"type": "error", "message": message})
