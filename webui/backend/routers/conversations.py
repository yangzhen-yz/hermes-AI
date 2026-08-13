"""Conversation CRUD endpoints."""
import uuid

from fastapi import APIRouter, Depends, HTTPException

from database import get_db, now_iso
from models import ConversationCreate, ConversationUpdate
from services.agent_router import SYSTEM_HERMES_AGENT

router = APIRouter()


def _agent_name_for(agent_id, db_row=None) -> str:
    """Resolve a display name for an agent_id."""
    if not agent_id or agent_id == SYSTEM_HERMES_AGENT["id"]:
        return SYSTEM_HERMES_AGENT["name"]
    if db_row and db_row.get("agent_name"):
        return db_row["agent_name"]
    return agent_id


@router.get("")
async def list_conversations(db=Depends(get_db)):
    """List all conversations, newest first, with agent display name."""
    cursor = await db.execute(
        """
        SELECT c.id, c.title, c.created_at, c.updated_at, c.agent_id, a.name AS agent_name
        FROM conversations c
        LEFT JOIN agents a ON c.agent_id = a.id
        ORDER BY c.updated_at DESC
        """
    )
    rows = await cursor.fetchall()
    await cursor.close()

    result = []
    for row in rows:
        d = dict(row)
        result.append(
            {
                "id": d["id"],
                "title": d["title"],
                "created_at": d["created_at"],
                "updated_at": d["updated_at"],
                "agent_id": d.get("agent_id") or "hermes",
                "agent_name": _agent_name_for(d.get("agent_id"), d),
            }
        )
    return result


@router.post("")
async def create_conversation(payload: ConversationCreate, db=Depends(get_db)):
    """Create a new conversation."""
    conv_id = str(uuid.uuid4())
    title = payload.title if payload.title else "新对话"
    agent_id = payload.agent_id if payload.agent_id else "hermes"
    created_at = now_iso()

    # If a non-system agent is specified, make sure it exists.
    if agent_id != SYSTEM_HERMES_AGENT["id"]:
        cursor = await db.execute("SELECT id FROM agents WHERE id = ?", (agent_id,))
        row = await cursor.fetchone()
        await cursor.close()
        if not row:
            raise HTTPException(status_code=404, detail="Specified agent not found")

    await db.execute(
        "INSERT INTO conversations (id, title, created_at, updated_at, agent_id) VALUES (?, ?, ?, ?, ?)",
        (conv_id, title, created_at, created_at, agent_id),
    )
    await db.commit()

    return {
        "id": conv_id,
        "title": title,
        "created_at": created_at,
        "updated_at": created_at,
        "agent_id": agent_id,
    }


@router.get("/{conversation_id}")
async def get_conversation(conversation_id: str, db=Depends(get_db)):
    """Get a conversation with all its messages."""
    cursor = await db.execute(
        """
        SELECT c.id, c.title, c.created_at, c.updated_at, c.agent_id, a.name AS agent_name
        FROM conversations c
        LEFT JOIN agents a ON c.agent_id = a.id
        WHERE c.id = ?
        """,
        (conversation_id,),
    )
    conv = await cursor.fetchone()
    await cursor.close()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    conv_d = dict(conv)

    cursor = await db.execute(
        "SELECT id, role, content, agent_id, created_at FROM messages "
        "WHERE conversation_id = ? ORDER BY id ASC",
        (conversation_id,),
    )
    msg_rows = await cursor.fetchall()
    await cursor.close()

    messages = [dict(r) for r in msg_rows]

    return {
        "id": conv_d["id"],
        "title": conv_d["title"],
        "created_at": conv_d["created_at"],
        "updated_at": conv_d["updated_at"],
        "agent_id": conv_d.get("agent_id") or "hermes",
        "agent_name": _agent_name_for(conv_d.get("agent_id"), conv_d),
        "messages": messages,
    }


@router.patch("/{conversation_id}")
async def update_conversation(
    conversation_id: str, payload: ConversationUpdate, db=Depends(get_db)
):
    """Update a conversation's title or agent."""
    cursor = await db.execute("SELECT * FROM conversations WHERE id = ?", (conversation_id,))
    conv = await cursor.fetchone()
    await cursor.close()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        conv_d = dict(conv)
        return {
            "id": conv_d["id"],
            "title": conv_d["title"],
            "created_at": conv_d["created_at"],
            "updated_at": conv_d["updated_at"],
            "agent_id": conv_d.get("agent_id") or "hermes",
        }

    if "agent_id" in updates and updates["agent_id"]:
        if updates["agent_id"] != SYSTEM_HERMES_AGENT["id"]:
            cursor = await db.execute(
                "SELECT id FROM agents WHERE id = ?", (updates["agent_id"],)
            )
            row = await cursor.fetchone()
            await cursor.close()
            if not row:
                raise HTTPException(status_code=404, detail="Specified agent not found")

    set_clauses = []
    values = []
    if "title" in updates and updates["title"] is not None:
        set_clauses.append("title = ?")
        values.append(updates["title"])
    if "agent_id" in updates and updates["agent_id"] is not None:
        set_clauses.append("agent_id = ?")
        values.append(updates["agent_id"])

    set_clauses.append("updated_at = ?")
    values.append(now_iso())
    values.append(conversation_id)

    await db.execute(
        f"UPDATE conversations SET {', '.join(set_clauses)} WHERE id = ?", values
    )
    await db.commit()

    cursor = await db.execute("SELECT * FROM conversations WHERE id = ?", (conversation_id,))
    conv = await cursor.fetchone()
    await cursor.close()
    conv_d = dict(conv)
    return {
        "id": conv_d["id"],
        "title": conv_d["title"],
        "created_at": conv_d["created_at"],
        "updated_at": conv_d["updated_at"],
        "agent_id": conv_d.get("agent_id") or "hermes",
    }


@router.delete("/{conversation_id}")
async def delete_conversation(conversation_id: str, db=Depends(get_db)):
    """Delete a conversation and (via cascade) its messages."""
    cursor = await db.execute("SELECT id FROM conversations WHERE id = ?", (conversation_id,))
    row = await cursor.fetchone()
    await cursor.close()
    if not row:
        raise HTTPException(status_code=404, detail="Conversation not found")

    # Foreign keys are ON, so messages cascade. Clean mappings explicitly.
    await db.execute("DELETE FROM messages WHERE conversation_id = ?", (conversation_id,))
    await db.execute(
        "DELETE FROM dify_conversation_mappings WHERE conversation_id = ?",
        (conversation_id,),
    )
    await db.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
    await db.commit()

    return {"detail": "Conversation deleted", "id": conversation_id}
