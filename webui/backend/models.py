"""Pydantic models for request validation and response serialization."""
from typing import List, Optional

from pydantic import BaseModel


# ---------------------------------------------------------------------------
# Messages
# ---------------------------------------------------------------------------
class MessageOut(BaseModel):
    id: int
    role: str
    content: str
    agent_id: Optional[str] = None
    created_at: str


# ---------------------------------------------------------------------------
# Conversations
# ---------------------------------------------------------------------------
class ConversationCreate(BaseModel):
    title: Optional[str] = None
    agent_id: Optional[str] = None


class ConversationUpdate(BaseModel):
    title: Optional[str] = None
    agent_id: Optional[str] = None


class ConversationOut(BaseModel):
    id: str
    title: str
    created_at: str
    updated_at: str
    agent_id: Optional[str] = "hermes"
    agent_name: Optional[str] = None


class ConversationDetail(BaseModel):
    id: str
    title: str
    created_at: str
    updated_at: str
    agent_id: Optional[str] = "hermes"
    agent_name: Optional[str] = None
    messages: List[MessageOut] = []


# ---------------------------------------------------------------------------
# Agents
# ---------------------------------------------------------------------------
class AgentCreate(BaseModel):
    name: str
    description: Optional[str] = None
    dify_api_key: str
    dify_api_base: Optional[str] = None
    dify_user: Optional[str] = None
    icon: Optional[str] = "bot"
    color: Optional[str] = "#1890ff"


class AgentUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    dify_api_key: Optional[str] = None
    dify_api_base: Optional[str] = None
    dify_user: Optional[str] = None
    icon: Optional[str] = None
    color: Optional[str] = None


class AgentOut(BaseModel):
    id: str
    name: str
    description: Optional[str] = None
    agent_type: str
    icon: str = "bot"
    color: str = "#1890ff"
    is_system: bool = False


# ---------------------------------------------------------------------------
# Chat
# ---------------------------------------------------------------------------
class ChatRequest(BaseModel):
    conversation_id: str
    message: str
    agent_id: Optional[str] = None
    model: Optional[str] = None


# ---------------------------------------------------------------------------
# Model providers
# ---------------------------------------------------------------------------
class ModelProviderCreate(BaseModel):
    id: str
    name: str
    api_base: str
    api_key: Optional[str] = None
    provider_type: str = "openai"
    is_enabled: bool = True


class ModelProviderUpdate(BaseModel):
    name: Optional[str] = None
    api_base: Optional[str] = None
    api_key: Optional[str] = None
    provider_type: Optional[str] = None
    is_enabled: Optional[bool] = None


class ModelProviderOut(BaseModel):
    id: str
    name: str
    api_base: str
    api_key: Optional[str] = None
    provider_type: str
    is_enabled: bool
    is_builtin: bool
    created_at: str
    updated_at: str


class ProviderModelOut(BaseModel):
    id: str
    provider_id: str
    provider_name: str
    model_id: str
    name: str
    is_enabled: bool


class SetDefaultModelRequest(BaseModel):
    model_ref: Optional[str] = None
