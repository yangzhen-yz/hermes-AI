"""Agent registry endpoints.

The system Hermes agent is always present (virtual, not stored in the
database). Dify agents are stored in the ``agents`` table and can be
created, updated, and deleted at runtime.
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException

from database import get_db, now_iso
from models import AgentCreate, AgentUpdate
from services.agent_router import SYSTEM_HERMES_AGENT

router = APIRouter()


def _row_to_agent(row, is_system: bool = False) -> dict:
    """Convert a database agent row to a public agent dict.

    The Dify API key is intentionally omitted from the response.
    """
    d = dict(row)
    return {
        "id": d["id"],
        "name": d["name"],
        "description": d.get("description"),
        "agent_type": d["agent_type"],
        "icon": d.get("icon") or "bot",
        "color": d.get("color") or "#1890ff",
        "is_system": is_system,
    }


@router.get("")
async def list_agents(db=Depends(get_db)):
    """List all registered agents (system Hermes + Dify agents)."""
    agents = [dict(SYSTEM_HERMES_AGENT)]

    cursor = await db.execute("SELECT * FROM agents ORDER BY created_at ASC")
    rows = await cursor.fetchall()
    await cursor.close()
    for row in rows:
        agents.append(_row_to_agent(row, is_system=False))

    return agents


@router.post("")
async def create_agent(payload: AgentCreate, db=Depends(get_db)):
    """Register a new Dify agent."""
    agent_id = str(uuid.uuid4())
    created_at = now_iso()

    cursor = await db.execute(
        """
        INSERT INTO agents
            (id, name, description, agent_type, dify_api_key, dify_api_base,
             dify_user, icon, color, created_at)
        VALUES (?, ?, ?, 'dify', ?, ?, ?, ?, ?, ?)
        """,
        (
            agent_id,
            payload.name,
            payload.description,
            payload.dify_api_key,
            payload.dify_api_base,
            payload.dify_user,
            payload.icon,
            payload.color,
            created_at,
        ),
    )
    await db.commit()
    await cursor.close()

    cursor = await db.execute("SELECT * FROM agents WHERE id = ?", (agent_id,))
    row = await cursor.fetchone()
    await cursor.close()

    return _row_to_agent(row, is_system=False)


@router.patch("/{agent_id}")
async def update_agent(agent_id: str, payload: AgentUpdate, db=Depends(get_db)):
    """Update an existing Dify agent's fields."""
    if agent_id == SYSTEM_HERMES_AGENT["id"]:
        raise HTTPException(status_code=400, detail="System agent cannot be modified")

    cursor = await db.execute("SELECT * FROM agents WHERE id = ?", (agent_id,))
    row = await cursor.fetchone()
    await cursor.close()
    if not row:
        raise HTTPException(status_code=404, detail="Agent not found")

    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return _row_to_agent(row, is_system=False)

    set_clauses = []
    values = []
    field_map = {
        "name": "name",
        "description": "description",
        "dify_api_key": "dify_api_key",
        "dify_api_base": "dify_api_base",
        "dify_user": "dify_user",
        "icon": "icon",
        "color": "color",
    }
    for field, value in updates.items():
        column = field_map.get(field)
        if column is None:
            continue
        set_clauses.append(f"{column} = ?")
        values.append(value)

    if set_clauses:
        values.append(agent_id)
        sql = f"UPDATE agents SET {', '.join(set_clauses)} WHERE id = ?"
        await db.execute(sql, values)
        await db.commit()

    cursor = await db.execute("SELECT * FROM agents WHERE id = ?", (agent_id,))
    row = await cursor.fetchone()
    await cursor.close()
    return _row_to_agent(row, is_system=False)


@router.delete("/{agent_id}")
async def delete_agent(agent_id: str, db=Depends(get_db)):
    """Delete a Dify agent. The system Hermes agent cannot be deleted."""
    if agent_id == SYSTEM_HERMES_AGENT["id"]:
        raise HTTPException(status_code=400, detail="System agent cannot be deleted")

    cursor = await db.execute("SELECT id FROM agents WHERE id = ?", (agent_id,))
    row = await cursor.fetchone()
    await cursor.close()
    if not row:
        raise HTTPException(status_code=404, detail="Agent not found")

    await db.execute("DELETE FROM agents WHERE id = ?", (agent_id,))
    # Clean up any Dify conversation mappings for this agent.
    await db.execute(
        "DELETE FROM dify_conversation_mappings WHERE agent_id = ?", (agent_id,)
    )
    await db.commit()

    return {"detail": "Agent deleted", "id": agent_id}
