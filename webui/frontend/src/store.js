import { reactive, computed } from 'vue'
import * as api from './api'

/**
 * Simple reactive global store (no pinia needed).
 */
export const store = reactive({
  // ---- App config ----
  config: null,
  configLoading: false,
  configError: null,

  // ---- Conversations ----
  conversations: [],
  conversationsLoading: false,

  activeConversationId: null,
  activeConversation: null, // { id, title, messages, agent_id }
  loadingConversation: false,

  // ---- Chat streaming ----
  streaming: false,
  sending: false,

  // ---- Agents ----
  agents: [],
  agentsLoading: false,
  currentAgent: null, // selected agent for new conversations
  showAgentPanel: false,

  // ---- UI ----
  sidebarCollapsed: false,
  mobileSidebarOpen: false,
  selectedModel: null,

  // ---- Left nav active view ----
  activeNav: 'conversations', // conversations | skills | automations | explore | models

  // ---- Model providers ----
  models: [],
  modelsLoading: false,
  modelProviders: [],
  modelProvidersLoading: false,
  defaultModelRef: null,

  // ---- Pending auto-send prompt (from sidebar quick entries) ----
  pendingPrompt: null,

  // ---- Auth (Dify account) ----
  user: null,
  authLoading: false,
  authChecked: false,

  // ---- Error banner ----
  error: null,
})

/* ------------------------------------------------------------------ */
/* Derived state                                                       */
/* ------------------------------------------------------------------ */

export const hasMessages = computed(
  () => !!store.activeConversation && store.activeConversation.messages.length > 0,
)

export const DEFAULT_MODELS = [
  { id: 'qwen3.6-27b', name: 'qwen3.6-27b' },
  { id: 'qwen2.5-72b', name: 'qwen2.5-72b' },
  { id: 'deepseek-v3', name: 'deepseek-v3' },
]

export const DEFAULT_QUICK_ACTIONS = [
  { label: '今日天气', prompt: '查询今日天气' },
  { label: '智能助手', prompt: '帮我规划今天的工作' },
  { label: '创建任务', prompt: '帮我创建一个任务清单' },
  { label: '知识问答', prompt: '什么是智能体？' },
]

export const models = computed(() => {
  if (store.models.length) return store.models
  if (store.config?.models?.length) return store.config.models
  return DEFAULT_MODELS
})

export const quickActions = computed(() => {
  if (store.config?.quick_actions?.length) return store.config.quick_actions
  return DEFAULT_QUICK_ACTIONS
})

export const appTitle = computed(() => store.config?.title || 'Hermes Chat')
export const appSubtitle = computed(() => store.config?.subtitle || '新对话')

/** The system (Hermes) agent, guaranteed to exist even if backend is down. */
export const SYSTEM_AGENT = {
  id: 'hermes',
  name: 'Hermes',
  description: '系统默认智能体，通用对话与任务编排',
  agent_type: 'system',
  icon: 'brain',
  color: '#2563eb',
  is_system: true,
}

/** All agents including the guaranteed system one. */
export const allAgents = computed(() => {
  const list = store.agents.length ? store.agents : []
  // Ensure a system agent is always present.
  if (!list.some((a) => a.is_system)) {
    return [SYSTEM_AGENT, ...list]
  }
  return list
})

/** Resolve an agent by id (falls back to the system agent). */
export function getAgentById(id) {
  if (!id) return SYSTEM_AGENT
  return allAgents.value.find((a) => String(a.id) === String(id)) || SYSTEM_AGENT
}

/** Currently selected agent for new conversations (defaults to system). */
export const currentAgentResolved = computed(
  () => store.currentAgent || SYSTEM_AGENT,
)

/* ------------------------------------------------------------------ */
/* Error helper                                                        */
/* ------------------------------------------------------------------ */

export function showError(msg) {
  store.error = msg
  clearTimeout(showError._t)
  showError._t = setTimeout(() => {
    store.error = null
  }, 5000)
}

export function clearError() {
  store.error = null
}

/* ------------------------------------------------------------------ */
/* Config                                                              */
/* ------------------------------------------------------------------ */

export async function loadConfig() {
  store.configLoading = true
  store.configError = null
  try {
    const cfg = await api.getConfig()
    store.config = cfg
    // Load default model from the new model management API.
    try {
      const def = await api.getDefaultModel()
      store.defaultModelRef = def.default_model_ref || null
    } catch {
      store.defaultModelRef = null
    }
    // Models are now loaded by loadModels(); set selectedModel there.
  } catch (e) {
    store.configError = e.message
  } finally {
    store.configLoading = false
  }
}

export async function loadModels() {
  store.modelsLoading = true
  try {
    const [models, providers, def] = await Promise.all([
      api.getModels(),
      api.getModelProviders(),
      api.getDefaultModel().catch(() => ({ default_model_ref: null })),
    ])
    store.models = Array.isArray(models) ? models : []
    store.modelProviders = Array.isArray(providers) ? providers : []
    store.defaultModelRef = def.default_model_ref || null

    if (!store.selectedModel) {
      if (store.defaultModelRef) {
        store.selectedModel = store.defaultModelRef
      } else if (store.models.length) {
        // Prefer the built-in Hermes model (hermes-agent) as the safe default.
        const hermes = store.models.find((m) => m.provider_id === 'hermes')
        const preferred = hermes || store.models.find((m) => m.model_id === 'qwen3.6-27b')
        store.selectedModel = (hermes || preferred) ? (hermes || preferred).id : store.models[0].id
      } else if (store.config?.models?.length) {
        const preferred = store.config.models.find((m) => m.id === 'qwen3.6-27b')
        store.selectedModel = preferred ? preferred.id : store.config.models[0].id
      } else {
        store.selectedModel = DEFAULT_MODELS[0].id
      }
    }
  } catch (e) {
    showError('加载模型列表失败')
    if (!store.selectedModel) {
      store.selectedModel = DEFAULT_MODELS[0].id
    }
  } finally {
    store.modelsLoading = false
  }
}

export function selectModel(modelRef) {
  store.selectedModel = modelRef
}

/* ------------------------------------------------------------------ */
/* Auth                                                                */
/* ------------------------------------------------------------------ */

export async function checkAuth() {
  try {
    const user = await api.getMe()
    store.user = user
    return user
  } catch {
    store.user = null
    return null
  } finally {
    store.authChecked = true
  }
}

export async function doLogin(email, password) {
  store.authLoading = true
  try {
    const user = await api.login({ email, password })
    store.user = user
    clearError()
    return user
  } catch (e) {
    showError(e.message || '登录失败')
    throw e
  } finally {
    store.authLoading = false
  }
}

export async function doLogout() {
  try {
    await api.logout()
  } catch {
    // ignore
  }
  store.user = null
  store.activeConversation = null
  store.activeConversationId = null
  store.conversations = []
}

/* ------------------------------------------------------------------ */
/* Agents                                                              */
/* ------------------------------------------------------------------ */

export async function loadAgents() {
  store.agentsLoading = true
  try {
    const list = await api.getAgents()
    store.agents = Array.isArray(list) ? list : []
    // Default the selected agent to the system agent if none selected.
    if (!store.currentAgent) {
      const sys = store.agents.find((a) => a.is_system)
      store.currentAgent = sys || SYSTEM_AGENT
    }
  } catch {
    store.agents = []
    if (!store.currentAgent) store.currentAgent = SYSTEM_AGENT
  } finally {
    store.agentsLoading = false
  }
}

export async function addAgent(data) {
  const agent = await api.createAgent(data)
  store.agents.push(agent)
  return agent
}

export async function removeAgent(id) {
  await api.deleteAgent(id)
  store.agents = store.agents.filter((a) => a.id !== id)
  if (store.currentAgent?.id === id) {
    store.currentAgent = store.agents.find((a) => a.is_system) || SYSTEM_AGENT
  }
}

export function selectAgent(agent) {
  store.currentAgent = agent
}

export function toggleAgentPanel(force) {
  store.showAgentPanel = typeof force === 'boolean' ? force : !store.showAgentPanel
}

/* ------------------------------------------------------------------ */
/* Conversations                                                       */
/* ------------------------------------------------------------------ */

export async function loadConversations() {
  store.conversationsLoading = true
  try {
    const list = await api.getConversations()
    store.conversations = Array.isArray(list) ? list : []
  } catch {
    store.conversations = []
    showError('加载会话列表失败')
  } finally {
    store.conversationsLoading = false
  }
}

/** Create a new conversation. Accepts optional { title, agent_id }. */
export async function createNewConversation(opts = {}) {
  try {
    const payload = {}
    if (opts.title) payload.title = opts.title
    if (opts.agent_id) payload.agent_id = opts.agent_id
    const conv = await api.createConversation(payload)
    store.conversations.unshift(conv)
    return conv
  } catch {
    showError('创建会话失败')
    return null
  }
}

export async function loadConversation(id) {
  if (!id) {
    store.activeConversationId = null
    store.activeConversation = null
    return
  }
  store.loadingConversation = true
  try {
    const conv = await api.getConversation(id)
    store.activeConversation = {
      id: conv.id,
      title: conv.title || '新对话',
      messages: Array.isArray(conv.messages) ? conv.messages : [],
      agent_id: conv.agent_id || null,
    }
    store.activeConversationId = id
  } catch {
    showError('加载会话失败')
  } finally {
    store.loadingConversation = false
  }
}

export async function removeConversation(id) {
  try {
    await api.deleteConversation(id)
    store.conversations = store.conversations.filter((c) => c.id !== id)
    if (store.activeConversationId === id) {
      store.activeConversationId = null
      store.activeConversation = null
    }
  } catch {
    showError('删除会话失败')
  }
}

export async function renameConversation(id, title) {
  try {
    await api.updateConversation(id, { title })
    const c = store.conversations.find((c) => c.id === id)
    if (c) c.title = title
    if (store.activeConversation?.id === id) {
      store.activeConversation.title = title
    }
  } catch {
    showError('重命名会话失败')
  }
}

/** Update the conversation's bound agent. */
export async function setConversationAgent(id, agentId) {
  try {
    await api.updateConversation(id, { agent_id: agentId })
    if (store.activeConversation?.id === id) {
      store.activeConversation.agent_id = agentId
    }
    const c = store.conversations.find((c) => c.id === id)
    if (c) c.agent_id = agentId
  } catch {
    showError('切换智能体失败')
  }
}

/* ------------------------------------------------------------------ */
/* Time helpers                                                        */
/* ------------------------------------------------------------------ */

export function formatTime(ts) {
  if (!ts) return ''
  const d = new Date(ts)
  if (isNaN(d.getTime())) return ''
  const now = new Date()
  const sameDay =
    d.getFullYear() === now.getFullYear() &&
    d.getMonth() === now.getMonth() &&
    d.getDate() === now.getDate()
  const pad = (n) => String(n).padStart(2, '0')
  if (sameDay) {
    return `${pad(d.getHours())}:${pad(d.getMinutes())}`
  }
  const yesterday = new Date(now)
  yesterday.setDate(now.getDate() - 1)
  const isYesterday =
    d.getFullYear() === yesterday.getFullYear() &&
    d.getMonth() === yesterday.getMonth() &&
    d.getDate() === yesterday.getDate()
  if (isYesterday) return '昨天'
  if (d.getFullYear() === now.getFullYear()) {
    return `${d.getMonth() + 1}月${d.getDate()}日`
  }
  return `${d.getFullYear()}/${d.getMonth() + 1}/${d.getDate()}`
}

/* ------------------------------------------------------------------ */
/* UI helpers                                                          */
/* ------------------------------------------------------------------ */

export function toggleSidebar() {
  store.sidebarCollapsed = !store.sidebarCollapsed
}

export function toggleMobileSidebar(force) {
  store.mobileSidebarOpen = typeof force === 'boolean' ? force : !store.mobileSidebarOpen
}
