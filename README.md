# Hermes AI 智能体平台

让工作更简单 —— 一个以对话驱动的智能体平台，整合 [Hermes Agent](https://github.com/NousResearch/hermes-agent) 的工具调用能力与 [Dify](https://dify.ai) 已发布的业务智能体，支持多模型切换、流式对话、技能与自动化任务管理。

## 功能特性

- **会话对话**：多轮对话 + SSE 流式输出，完整保留历史记录
- **智能体调度**：内置 Hermes Agent（系统智能体），可注册并接入 Dify 智能体；通过 `@智能体名` 在对话中实时切换
- **智能体探索**：浏览 Dify 中已发布的智能体并直接发起对话
- **模型管理**：对接 GPUStack，列出可用模型，单条消息即可切换底层 LLM
- **技能**：展示 Hermes Agent 已安装的技能清单
- **自动化**：创建周期性 / 单次后台定时任务
- **认证**：基于 Session Cookie 的登录登出，用户账户对接 Dify PostgreSQL

## 技术栈

| 层 | 技术 |
| --- | --- |
| 后端 | FastAPI、Uvicorn、aiosqlite、httpx、pydantic |
| 前端 | Vue 3、Vite 5、Tailwind CSS 3、lucide-vue-next、marked |
| 数据库 | SQLite（业务数据）+ PostgreSQL（Dify 账户认证） |
| 智能体 | Hermes Agent（OpenAI 兼容 API）、Dify |
| 部署 | Docker、docker-compose |

## 项目结构

```
hermesAI/
├── hermes/                     # Hermes Agent 容器编排
│   ├── docker-compose.yaml     # 拉取官方镜像并对接 GPUStack
│   └── Dockerfile              # Hermes Agent 镜像构建（参考用）
├── webui/                      # 平台主应用
│   ├── backend/                # FastAPI 后端
│   │   ├── main.py             # 应用入口、路由注册
│   │   ├── config.py           # 环境变量配置
│   │   ├── auth.py             # 认证依赖
│   │   ├── database.py         # SQLite 连接与初始化
│   │   ├── models.py           # Pydantic 模型
│   │   ├── routers/            # API 路由（agents/chat/conversations/...）
│   │   └── services/           # 业务服务（hermes/dify/model）
│   ├── frontend/               # Vue 3 前端
│   │   └── src/components/     # 业务组件
│   ├── Dockerfile              # 多阶段构建（前端构建 + 后端运行）
│   ├── docker-compose.yml      # 一键部署
│   └── .env.example            # 环境变量示例
└── .gitignore
```

## 快速开始（Docker 部署）

推荐使用 Docker Compose 部署，分两步：先启动 Hermes Agent，再启动 WebUI。

### 1. 启动 Hermes Agent

```bash
cd hermes
docker compose up -d
```

- API 服务：`http://localhost:8642`
- 管理仪表盘：`http://localhost:9119`

### 2. 启动 WebUI

```bash
cd webui
docker compose up -d
```

访问 `http://localhost:8080` 即可使用。

> 部署前请按需修改 `hermes/docker-compose.yaml` 与 `webui/docker-compose.yml` 中的模型地址、API Key 等配置。

## 本地开发

### 后端

```bash
cd webui/backend
pip install -r requirements.txt
cp ../.env.example .env   # 按实际填写
python main.py            # 默认监听 0.0.0.0:8000
```

### 前端

```bash
cd webui/frontend
pnpm install
pnpm dev                  # 默认监听 http://localhost:5175
```

> 前端开发服务器通过 Vite 代理 `/api` 到后端。`vite.config.js` 中 `proxy.target` 需与后端实际端口一致（默认指向 `http://localhost:8006`，若后端使用默认 8000 端口，请同步修改）。

## 配置说明

所有配置通过环境变量注入，见 [webui/.env.example](webui/.env.example)。主要项：

| 变量 | 说明 | 默认值 |
| --- | --- | --- |
| `HERMES_API_URL` | Hermes Agent OpenAI 兼容 API 地址 | `http://localhost:8642/v1` |
| `HERMES_API_KEY` | Hermes Agent API 密钥 | — |
| `HERMES_MODEL` | 默认模型 | `hermes-agent` |
| `GPUSTACK_API_BASE` / `GPUSTACK_API_KEY` | GPUStack 模型列表服务 | — |
| `DIFY_API_BASE` / `DIFY_API_KEY` / `DIFY_USER` | Dify 智能体接入 | — |
| `DIFY_DB_*` | Dify PostgreSQL 账户认证 | — |
| `APP_TITLE` / `APP_SUBTITLE` | 应用标题与副标题 | `Hermes AI` / `让工作更简单。` |
| `APP_HOST` / `APP_PORT` | 监听地址与端口 | `0.0.0.0` / `8000` |
| `WEBUI_DB_PATH` | SQLite 数据库路径 | `data/chat.db` |
| `SESSION_SECRET_KEY` | Session 签名密钥（生产环境务必修改） | `change-me-in-production` |

## API 概览

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/health` | 健康检查 |
| POST | `/api/login` / `/api/logout` | 登录 / 登出 |
| GET \| POST \| PATCH \| DELETE | `/api/agents` | 智能体注册表管理 |
| GET \| POST \| DELETE | `/api/conversations` | 会话管理 |
| POST | `/api/chat/stream` | 流式对话（SSE） |
| GET | `/api/models` | 可用模型列表 |
| GET | `/api/skills` | Hermes 技能列表 |
| GET \| POST | `/api/automations` | 自动化任务 |
| GET | `/api/dify-explore` | Dify 智能体探索 |

## 安全注意事项

- `hermes/data/` 是 Hermes Agent 容器的运行时挂载目录（含数据库、密钥、日志），已通过 `.gitignore` 忽略，请勿提交。
- `webui/backend/.env` 含敏感信息，同样已忽略；仓库仅保留 `.env.example` 模板。
- `docker-compose` 文件中若包含真实 API Key，推送到公开仓库前请改为环境变量引用，避免密钥泄露。
- 生产环境务必修改 `SESSION_SECRET_KEY`。
