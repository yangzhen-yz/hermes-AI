"""Agent mention parsing and routing.

Supports ``@agent_name`` mentions at the start of a message to route
the conversation to a specific registered agent. The Hermes system
agent can be referenced as ``@hermes`` / ``@hermes agent``.
"""
import re
from typing import Optional, Tuple

from config import (
    HERMES_AGENT_COLOR,
    HERMES_AGENT_DESC,
    HERMES_AGENT_ICON,
    HERMES_AGENT_NAME,
)

# The system Hermes agent is always available and cannot be deleted.
SYSTEM_HERMES_AGENT = {
    "id": "hermes",
    "name": HERMES_AGENT_NAME,
    "description": HERMES_AGENT_DESC,
    "agent_type": "hermes",
    "icon": HERMES_AGENT_ICON,
    "color": HERMES_AGENT_COLOR,
    "is_system": True,
}

# Match an @mention at the very start of the message. The agent name
# runs until the first whitespace.
_MENTION_RE = re.compile(r"^\s*@([^\s@]+)(?:\s+(.*))?$", re.DOTALL)

# Aliases that resolve to the system Hermes agent (case-insensitive).
_HERMES_ALIASES = {"hermes", "hermesagent", "hermes-agent", "hermes_agent"}


def parse_agent_mention(message: str) -> Tuple[Optional[str], str]:
    """Detect an ``@agent_name`` mention at the start of ``message``.

    Returns:
        ``(agent_name, cleaned_message)`` when a mention is found, where
        ``cleaned_message`` has the leading ``@agent_name`` removed.
        Otherwise ``(None, message)`` unchanged.
    """
    if not message:
        return None, message

    match = _MENTION_RE.match(message)
    if not match:
        return None, message

    agent_name = match.group(1)
    remainder = match.group(2)
    cleaned = remainder if remainder is not None else ""
    return agent_name, cleaned.strip()


async def resolve_agent(agent_name: str, db) -> Optional[dict]:
    """Resolve a mentioned agent name to an agent record.

    Checks the system Hermes agent aliases first, then queries the
    ``agents`` table using case-insensitive name matching.

    Args:
        agent_name: The raw name extracted from the ``@`` mention.
        db: An open aiosqlite connection (with row factory).

    Returns:
        Agent dict (``{id, name, agent_type, ...}``) or ``None``.
    """
    if not agent_name:
        return None

    name_lower = agent_name.lower().strip()
    if name_lower in _HERMES_ALIASES:
        return dict(SYSTEM_HERMES_AGENT)

    cursor = await db.execute(
        "SELECT * FROM agents WHERE LOWER(name) = LOWER(?)", (agent_name,)
    )
    row = await cursor.fetchone()
    await cursor.close()
    if row:
        return dict(row)
    return None
