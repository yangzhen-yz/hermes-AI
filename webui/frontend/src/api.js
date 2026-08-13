/**
 * API client for Hermes AI backend.
 * All endpoints are proxied via Vite dev server (/api -> http://localhost:8000).
 */

const BASE = '/api'

async function request(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, {
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      ...(options.headers || {}),
    },
    ...options,
  })

  if (!res.ok) {
    let detail = ''
    try {
      const errBody = await res.json()
      detail = errBody.detail || errBody.message || JSON.stringify(errBody)
    } catch {
      detail = await res.text().catch(() => '')
    }
    throw new Error(`请求失败 (${res.status}) ${detail}`)
  }

  if (res.status === 204) return null
  return res.json()
}

/* ------------------------------------------------------------------ */
/* Config                                                              */
/* ------------------------------------------------------------------ */

/** GET /api/config -> { title, subtitle, models, quick_actions } */
export function getConfig() {
  return request('/config')
}

/* ------------------------------------------------------------------ */
/* Model providers                                                    */
/* ------------------------------------------------------------------ */

/** GET /api/models -> [{ id, provider_id, provider_name, model_id, name, is_enabled }] */
export function getModels() {
  return request('/models')
}

/** GET /api/model-providers -> [ModelProviderOut] */
export function getModelProviders() {
  return request('/model-providers')
}

/** POST /api/model-providers body: { id, name, api_base, api_key?, provider_type?, is_enabled? } */
export function createModelProvider(data) {
  return request('/model-providers', { method: 'POST', body: JSON.stringify(data) })
}

/** PUT /api/model-providers/{id} body: partial fields */
export function updateModelProvider(id, data) {
  return request(`/model-providers/${encodeURIComponent(id)}`, {
    method: 'PUT',
    body: JSON.stringify(data),
  })
}

/** DELETE /api/model-providers/{id} */
export function deleteModelProvider(id) {
  return request(`/model-providers/${encodeURIComponent(id)}`, { method: 'DELETE' })
}

/** POST /api/model-providers/{id}/refresh */
export function refreshProviderModels(id) {
  return request(`/model-providers/${encodeURIComponent(id)}/refresh`, { method: 'POST' })
}

/** GET /api/model-defaults -> { default_model_ref } */
export function getDefaultModel() {
  return request('/model-defaults')
}

/** POST /api/model-defaults body: { model_ref } */
export function setDefaultModel(modelRef) {
  return request('/model-defaults', {
    method: 'POST',
    body: JSON.stringify({ model_ref: modelRef }),
  })
}

/* ------------------------------------------------------------------ */
/* Auth (Dify accounts)                                               */
/* ------------------------------------------------------------------ */

/** POST /api/auth/login body: { email, password } */
export function login(data) {
  return request('/auth/login', {
    method: 'POST',
    body: JSON.stringify(data),
  })
}

/** POST /api/auth/logout */
export function logout() {
  return request('/auth/logout', { method: 'POST' })
}

/** GET /api/auth/me */
export function getMe() {
  return request('/auth/me')
}

/* ------------------------------------------------------------------ */
/* Agents                                                              */
/* ------------------------------------------------------------------ */

/** GET /api/agents -> [{ id, name, description, agent_type, icon, color, is_system }] */
export function getAgents() {
  return request('/agents')
}

/** POST /api/agents  body: { name, description, dify_api_key, dify_api_base?, dify_user?, icon?, color? } */
export function createAgent(data) {
  return request('/agents', {
    method: 'POST',
    body: JSON.stringify(data),
  })
}

/** DELETE /api/agents/{id} */
export function deleteAgent(id) {
  return request(`/agents/${id}`, {
    method: 'DELETE',
  })
}

/* ------------------------------------------------------------------ */
/* Conversations                                                       */
/* ------------------------------------------------------------------ */

/** GET /api/conversations -> [{ id, title, created_at, updated_at, agent_id, agent_name }] */
export function getConversations() {
  return request('/conversations')
}

/** POST /api/conversations  body: { title?, agent_id? } */
export function createConversation(data = {}) {
  const body =
    typeof data === 'string' ? { title: data } : data
  return request('/conversations', {
    method: 'POST',
    body: JSON.stringify(body),
  })
}

/** GET /api/conversations/{id} -> { id, title, messages, agent_id } */
export function getConversation(id) {
  return request(`/conversations/${id}`)
}

/** DELETE /api/conversations/{id} */
export function deleteConversation(id) {
  return request(`/conversations/${id}`, {
    method: 'DELETE',
  })
}

/** PATCH /api/conversations/{id}  body: { title } or { agent_id } */
export function updateConversation(id, data) {
  const body =
    typeof data === 'string' ? { title: data } : data
  return request(`/conversations/${id}`, {
    method: 'PATCH',
    body: JSON.stringify(body),
  })
}

/* ------------------------------------------------------------------ */
/* Chat streaming (SSE)                                                */
/* ------------------------------------------------------------------ */

/**
 * POST /api/chat/stream
 *   body: { conversation_id, message, agent_id?, model? }
 *   SSE:
 *     data: {"type":"agent_info","agent_name":"...","agent_type":"..."}
 *     data: {"type":"chunk","content":"..."}
 *     data: {"type":"done","conversation_id":"..."}
 *     data: {"type":"error","message":"..."}
 *
 * @param {Object} payload - { conversation_id, message, agent_id?, model? }
 * @param {Object} handlers - { onChunk, onAgentInfo, onDone, onError, signal }
 */
export async function streamChat(payload, { onChunk, onAgentInfo, onDone, onError, signal } = {}) {
  let res
  try {
    res = await fetch(`${BASE}/chat/stream`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'text/event-stream',
      },
      body: JSON.stringify(payload),
      signal,
    })
  } catch (e) {
    if (e.name === 'AbortError') {
      onDone?.()
      return
    }
    onError?.(e)
    return
  }

  if (!res.ok) {
    let detail = ''
    try {
      const errBody = await res.json()
      detail = errBody.detail || errBody.message || ''
    } catch {
      detail = await res.text().catch(() => '')
    }
    onError?.(new Error(`请求失败 (${res.status}) ${detail}`))
    return
  }

  const reader = res.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''

  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) break

      buffer += decoder.decode(value, { stream: true })

      const lines = buffer.split('\n')
      // Keep the last (possibly incomplete) line in the buffer
      buffer = lines.pop()

      for (const rawLine of lines) {
        const line = rawLine.trim()
        if (!line || !line.startsWith('data:')) continue

        const data = line.slice(5).trim()
        if (!data) continue
        if (data === '[DONE]') {
          onDone?.()
          return
        }
        try {
          const parsed = JSON.parse(data)
          switch (parsed.type) {
            case 'chunk':
              if (parsed.content != null) onChunk?.(parsed.content)
              break
            case 'agent_info':
              onAgentInfo?.(parsed)
              break
            case 'done':
              onDone?.(parsed)
              return
            case 'error':
              onError?.(new Error(parsed.message || parsed.content || '服务端流式错误'))
              return
          }
        } catch {
          // Not valid JSON, skip
        }
      }
    }
    // Stream ended naturally
    onDone?.()
  } catch (e) {
    if (e.name === 'AbortError') {
      onDone?.()
      return
    }
    onError?.(e)
  } finally {
    try {
      reader.releaseLock()
    } catch {
      /* noop */
    }
  }
}

/* ------------------------------------------------------------------ */
/* Skills                                                              */
/* ------------------------------------------------------------------ */

/** GET /api/skills -> { skills: [...], total } */
export function getSkills(offlineOnly = true) {
  return request(`/skills?offline_only=${offlineOnly ? 'true' : 'false'}`)
}

/** GET /api/skills/market -> { market: [...], total } */
export function getSkillsMarket() {
  return request('/skills/market')
}

/** POST /api/skills/upload  (multipart/form-data: file, category) */
export function uploadSkill(file, category = 'custom') {
  const fd = new FormData()
  fd.append('file', file)
  fd.append('category', category)
  return request('/skills/upload', { method: 'POST', body: fd })
}

/** DELETE /api/skills/{category}/{name}  (name may be empty for flat skills) */
export function deleteSkill(category, name) {
  const path = name
    ? `/skills/${encodeURIComponent(category)}/${encodeURIComponent(name)}`
    : `/skills/${encodeURIComponent(category)}`
  return request(path, { method: 'DELETE' })
}

/** GET /api/skills/{category}/{name} -> full metadata + SKILL.md body (content) */
export function getSkillDetail(category, name = '') {
  const path = name
    ? `/skills/${encodeURIComponent(category)}/${encodeURIComponent(name)}`
    : `/skills/${encodeURIComponent(category)}`
  return request(path)
}

/** Split a skill's stored path ("category/name") into [category, name].
 *  Normalizes Windows backslashes to forward slashes first. */
export function splitSkillPath(path) {
  if (!path) return ['custom', '']
  const normalized = path.replace(/\\/g, '/')
  const parts = normalized.split('/')
  if (parts.length >= 2) return [parts[0], parts[1]]
  return [parts[0], '']
}

/* ------------------------------------------------------------------ */
/* Automations (cron tasks)                                           */
/* ------------------------------------------------------------------ */

/** GET /api/automations -> { jobs: [...], total } */
export function getAutomations() {
  return request('/automations')
}

/** POST /api/automations body: { name, prompt, schedule_expr, model?, enabled?, skill? } */
export function createAutomation(data) {
  return request('/automations', {
    method: 'POST',
    body: JSON.stringify(data),
  })
}

/** PUT /api/automations/{id} body: partial fields */
export function updateAutomation(id, data) {
  return request(`/automations/${id}`, {
    method: 'PUT',
    body: JSON.stringify(data),
  })
}

/** DELETE /api/automations/{id} */
export function deleteAutomation(id) {
  return request(`/automations/${id}`, {
    method: 'DELETE',
  })
}

/** POST /api/automations/{id}/toggle */
export function toggleAutomation(id) {
  return request(`/automations/${id}/toggle`, { method: 'POST' })
}

/* ------------------------------------------------------------------ */
/* Dify agent exploration                                              */
/* ------------------------------------------------------------------ */

/** GET /api/dify/agents -> { agents: [{ id, name, mode, mode_label, status }], total } */
export function getDifyAgents() {
  return request('/dify/agents')
}

/**
 * POST /api/dify/agents/{app_id}/join
 * body: { nick_name, group_id?, user_name?, user_type?, im_user_type?, user_area? }
 */
export function joinDifyAgentToGroup(appId, data) {
  return request(`/dify/agents/${encodeURIComponent(appId)}/join`, {
    method: 'POST',
    body: JSON.stringify(data),
  })
}

/**
 * GET /api/dify/agents/{app_id}/group/{group_id}/status
 * Check whether a Dify agent already belongs to the given PMF IM group.
 */
export function getDifyAgentGroupStatus(appId, groupId) {
  return request(`/dify/agents/${encodeURIComponent(appId)}/group/${encodeURIComponent(groupId)}/status`)
}

/**
 * DELETE /api/dify/agents/{app_id}/group/{group_id}
 * Remove a Dify agent from the given PMF IM group.
 */
export function leaveDifyAgentFromGroup(appId, groupId) {
  return request(`/dify/agents/${encodeURIComponent(appId)}/group/${encodeURIComponent(groupId)}`, {
    method: 'DELETE',
  })
}

/**
 * POST /api/dify/chat
 *   body: { app_id, query, user?, conversation_id? }
 *   SSE (same envelope as streamChat): chunk / done / error
 *
 * @param {Object} payload - { app_id, query, user?, conversation_id? }
 * @param {Object} handlers - { onChunk, onDone, onError, signal }
 */
export async function streamDifyChat(payload, { onChunk, onDone, onError, signal } = {}) {
  let res
  try {
    res = await fetch(`${BASE}/dify/chat`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'text/event-stream',
      },
      body: JSON.stringify(payload),
      credentials: 'include',
      signal,
    })
  } catch (e) {
    if (e.name === 'AbortError') {
      onDone?.()
      return
    }
    onError?.(e)
    return
  }

  if (!res.ok) {
    let detail = ''
    try {
      const errBody = await res.json()
      detail = errBody.detail || errBody.message || ''
    } catch {
      detail = await res.text().catch(() => '')
    }
    onError?.(new Error(`请求失败 (${res.status}) ${detail}`))
    return
  }

  const reader = res.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''

  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) break

      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop()

      for (const rawLine of lines) {
        const line = rawLine.trim()
        if (!line || !line.startsWith('data:')) continue
        const data = line.slice(5).trim()
        if (!data || data === '[DONE]') continue
        try {
          const parsed = JSON.parse(data)
          if (parsed.type === 'chunk') {
            if (parsed.content != null) onChunk?.(parsed.content)
          } else if (parsed.type === 'done') {
            onDone?.(parsed)
            return
          } else if (parsed.type === 'error') {
            onError?.(new Error(parsed.message || '服务端流式错误'))
            return
          }
        } catch {
          // skip non-JSON lines
        }
      }
    }
    onDone?.()
  } catch (e) {
    if (e.name === 'AbortError') {
      onDone?.()
      return
    }
    onError?.(e)
  } finally {
    try {
      reader.releaseLock()
    } catch {
      /* noop */
    }
  }
}
