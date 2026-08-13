"""Async SQLite database layer using aiosqlite.

Provides schema initialization, a connection context manager, and a
FastAPI dependency for request-scoped connections.
"""
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone

import aiosqlite

from config import DB_PATH

# Resolve the database path relative to this file so it is stable
# regardless of the current working directory.
_BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
if os.path.isabs(DB_PATH):
    _DB_PATH = DB_PATH
else:
    _DB_PATH = os.path.join(_BACKEND_DIR, DB_PATH)

# Enable foreign key support (cascade deletes) on every connection.
_PRAGMA_ON_CONNECT = "PRAGMA foreign_keys = ON;"


def now_iso() -> str:
    """Return the current UTC time as an ISO-8601 string."""
    return datetime.now(timezone.utc).isoformat()


_SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL DEFAULT '新对话',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    agent_id TEXT DEFAULT 'hermes'
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    agent_id TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS agents (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT,
    agent_type TEXT NOT NULL,
    dify_api_key TEXT,
    dify_api_base TEXT,
    dify_user TEXT,
    icon TEXT DEFAULT 'bot',
    color TEXT DEFAULT '#1890ff',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dify_conversation_mappings (
    conversation_id TEXT NOT NULL,
    agent_id TEXT NOT NULL,
    dify_conversation_id TEXT,
    PRIMARY KEY (conversation_id, agent_id)
);

CREATE INDEX IF NOT EXISTS idx_messages_conversation
    ON messages(conversation_id);

CREATE TABLE IF NOT EXISTS model_providers (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    api_base TEXT NOT NULL,
    api_key TEXT,
    provider_type TEXT NOT NULL DEFAULT 'openai',
    is_enabled INTEGER NOT NULL DEFAULT 1,
    is_builtin INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS provider_models (
    provider_id TEXT NOT NULL,
    model_id TEXT NOT NULL,
    name TEXT NOT NULL,
    is_enabled INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (provider_id, model_id),
    FOREIGN KEY (provider_id) REFERENCES model_providers(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_provider_models_provider
    ON provider_models(provider_id);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


async def init_db() -> None:
    """Create the database file (and parent directory) plus all tables."""
    os.makedirs(os.path.dirname(_DB_PATH), exist_ok=True)
    async with aiosqlite.connect(_DB_PATH) as db:
        await db.execute(_PRAGMA_ON_CONNECT)
        await db.executescript(_SCHEMA)
        await db.commit()


@asynccontextmanager
async def connect():
    """Open a short-lived connection with row factory enabled.

    Use this for self-contained operations (e.g. inside the streaming
    chat generator) where a request-scoped dependency is not available.
    """
    db = await aiosqlite.connect(_DB_PATH)
    db.row_factory = aiosqlite.Row
    await db.execute(_PRAGMA_ON_CONNECT)
    try:
        yield db
    finally:
        await db.close()


async def get_db():
    """FastAPI dependency yielding a request-scoped connection."""
    db = await aiosqlite.connect(_DB_PATH)
    db.row_factory = aiosqlite.Row
    await db.execute(_PRAGMA_ON_CONNECT)
    try:
        yield db
    finally:
        await db.close()
