"""Application configuration loaded from environment variables."""
import os

from dotenv import load_dotenv

# Load local .env if present; existing env vars take precedence.
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"), override=False)

# Hermes Agent API (OpenAI-compatible)
HERMES_API_URL = os.getenv("HERMES_API_URL", "http://localhost:8642/v1")
HERMES_API_KEY = os.getenv("HERMES_API_KEY", "e0e108f9d02f319e759e6dcc4d80448911a76c2aa139ef924308f3ef22225dcd")
HERMES_MODEL = os.getenv("HERMES_MODEL", "hermes-agent")

# GPUStack (underlying model provider) — used to list available chat models.
GPUSTACK_API_BASE = os.getenv("GPUSTACK_API_BASE", "http://10.203.35.99:9090/v1")
GPUSTACK_API_KEY = os.getenv("GPUSTACK_API_KEY", "")

# Optional hard-coded list of chat models. If set, it overrides the GPUStack lookup.
# Format: id:name,id:name  (e.g. "qwen3.6-27b:Qwen3.6 27B,qwen3.5-9b:Qwen3.5 9B")
AVAILABLE_MODELS = os.getenv("AVAILABLE_MODELS", "")

# Dify API defaults (for integrating published Dify agents)
DIFY_API_BASE = os.getenv("DIFY_API_BASE", "http://10.203.4.13/v1")
DIFY_API_KEY = os.getenv("DIFY_API_KEY", "app-e3yXXyxk9cP6iOEFSClCWOWp")
DIFY_USER = os.getenv("DIFY_USER", "abc-123")

# App
APP_TITLE = os.getenv("APP_TITLE", "Hermes AI")
APP_SUBTITLE = os.getenv("APP_SUBTITLE", "让工作更简单。")
APP_HOST = os.getenv("APP_HOST", "0.0.0.0")
APP_PORT = int(os.getenv("APP_PORT", "8000"))

# Database (use WEBUI_DB_PATH to avoid conflict with TRAE runtime's DB_PATH)
DB_PATH = os.getenv("WEBUI_DB_PATH", "data/chat.db")

# Dify Postgres (used for authenticating users against Dify's accounts table)
DIFY_DB_HOST = os.getenv("DIFY_DB_HOST", "10.203.4.13")
DIFY_DB_PORT = int(os.getenv("DIFY_DB_PORT", "5432"))
DIFY_DB_USER = os.getenv("DIFY_DB_USER", "postgres")
DIFY_DB_PASSWORD = os.getenv("DIFY_DB_PASSWORD", "difyai123456")
DIFY_DB_NAME = os.getenv("DIFY_DB_NAME", "dify")

# Session cookie signing key (change in production)
SESSION_SECRET_KEY = os.getenv("SESSION_SECRET_KEY", "change-me-in-production")

# Hermes system agent display info
HERMES_AGENT_NAME = os.getenv("HERMES_AGENT_NAME", "Hermes Agent")
HERMES_AGENT_DESC = os.getenv(
    "HERMES_AGENT_DESC",
    "具备长期记忆、技能与工具调用能力的智能体，支持计算机操作。",
)
HERMES_AGENT_ICON = os.getenv("HERMES_AGENT_ICON", "hermes")
HERMES_AGENT_COLOR = os.getenv("HERMES_AGENT_COLOR", "#1890ff")

# Quick actions
QUICK_ACTIONS = [
    {"label": "今日天气", "prompt": "请帮我查询今天的天气情况"},
    {"label": "智能助手", "prompt": "你有哪些技能和能力？"},
    {"label": "创建任务", "prompt": "帮我创建一个定时任务"},
    {"label": "知识问答", "prompt": "请介绍一下你自己"},
]
