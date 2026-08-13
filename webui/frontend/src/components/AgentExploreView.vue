<script setup>
import { ref, computed, nextTick, watch, onMounted, reactive } from 'vue'
import {
  Bot,
  Search,
  Send,
  Square,
  Plus,
  ArrowLeft,
  ArrowRight,
  AlertCircle,
  X,
  Copy,
  Check,
  Tag,
  Filter,
  Settings,
} from 'lucide-vue-next'
import {
  getDifyAgents,
  streamDifyChat,
  joinDifyAgentToGroup,
  leaveDifyAgentFromGroup,
  getDifyAgentGroupStatus,
} from '../api'
import { renderMarkdown } from '../markdown'

const loading = ref(false)
const errorMsg = ref('')
const agents = ref([])
const keyword = ref('')
// Tag filtering state.
const tagIndex = ref([]) // distinct tags returned by the backend
const onlyTagged = ref(true) // hide agents with no Dify tags by default
const selectedTags = ref([]) // active tag filter chips (OR semantics)

const STORAGE_KEY = 'hermes_dify_explore_history_v1'
const LAST_KEY = 'hermes_dify_explore_last_v1'

// Per-agent conversation history persisted in localStorage:
// { [app_id]: { messages: [...], conversation_id: string|null } }
function loadStore() {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY) || '{}')
  } catch {
    return {}
  }
}
function loadLastId() {
  try {
    return localStorage.getItem(LAST_KEY) || null
  } catch {
    return null
  }
}
function saveLastId(id) {
  try {
    if (id) localStorage.setItem(LAST_KEY, id)
    else localStorage.removeItem(LAST_KEY)
  } catch {
    /* ignore */
  }
}
function saveStore(data) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(data))
  } catch {
    /* storage full or unavailable: ignore */
  }
}
function persistAgent(agent, msgs, convId) {
  const data = loadStore()
  data[agent.id] = { messages: msgs, conversation_id: convId }
  saveStore(data)
}
function clearAgentStore(agent) {
  const data = loadStore()
  delete data[agent.id]
  saveStore(data)
}
// mark each agent with whether it has saved history (for a badge in the list)
const historyMap = computed(() => {
  const data = loadStore()
  const map = {}
  for (const a of agents.value) {
    const rec = data[a.id]
    map[a.id] = rec && rec.messages && rec.messages.length ? rec.messages.length : 0
  }
  return map
})

const selected = ref(null) // selected agent object
const messages = ref([]) // [{ role, content, created_at }]
const streaming = ref(false)
const streamingIndex = ref(-1)
const stickToBottom = ref(true)
const conversationId = ref(null)
const inputText = ref('')
const scrollRef = ref(null)
const copiedState = reactive({})
let abortController = null

const filteredAgents = computed(() => {
  const k = keyword.value.trim().toLowerCase()
  const tags = selectedTags.value
  return agents.value.filter((a) => {
    if (onlyTagged.value && !a.has_tag) return false
    if (tags.length && !tags.some((t) => (a.tags || []).includes(t))) return false
    if (k && !a.name.toLowerCase().includes(k)) return false
    return true
  })
})

onMounted(async () => {
  await loadAgents()
  // Auto-restore the last selected agent so switching tabs keeps you in context.
  const lastId = loadLastId()
  if (lastId) {
    const last = agents.value.find((a) => a.id === lastId)
    if (last) selectAgent(last)
  }
})

async function loadAgents() {
  loading.value = true
  errorMsg.value = ''
  try {
    const data = await getDifyAgents()
    agents.value = data.agents || []
    tagIndex.value = data.tag_index || []
  } catch (e) {
    errorMsg.value = e.message || '加载智能体失败'
  } finally {
    loading.value = false
  }
}

function toggleTag(tag) {
  const arr = selectedTags.value
  const idx = arr.indexOf(tag)
  if (idx >= 0) arr.splice(idx, 1)
  else arr.push(tag)
}

function selectAgent(agent) {
  selected.value = agent
  saveLastId(agent.id)
  // Restore this agent's saved conversation instead of starting blank.
  const rec = loadStore()[agent.id]
  messages.value = rec?.messages ? rec.messages.map((m) => ({ ...m })) : []
  conversationId.value = rec?.conversation_id || null
  nextTick(() => inputRef.value?.focus?.())
}

function clearCurrentConversation() {
  if (!selected.value) return
  messages.value = []
  conversationId.value = null
  clearAgentStore(selected.value)
}

function backToList() {
  selected.value = null
  saveLastId(null)
}

function onScroll() {
  const el = scrollRef.value
  if (!el) return
  stickToBottom.value = el.scrollHeight - el.scrollTop - el.clientHeight < 120
}

function scrollToBottom(force = false) {
  nextTick(() => {
    const el = scrollRef.value
    if (!el) return
    if (force || stickToBottom.value) el.scrollTop = el.scrollHeight
  })
}

watch(
  () => messages.value.length,
  () => scrollToBottom(true),
)

async function handleSend() {
  const text = inputText.value
  if (!text || !text.trim() || streaming.value || !selected.value) return
  inputText.value = ''

  messages.value.push({ role: 'user', content: text, created_at: new Date().toISOString() })
  messages.value.push({ role: 'assistant', content: '', created_at: new Date().toISOString() })
  streamingIndex.value = messages.value.length - 1
  streaming.value = true
  stickToBottom.value = true
  scrollToBottom(true)

  abortController = new AbortController()
  await streamDifyChat(
    {
      app_id: selected.value.id,
      query: text,
      conversation_id: conversationId.value || undefined,
    },
    {
      onChunk: (chunk) => {
        if (messages.value[streamingIndex.value]) {
          messages.value[streamingIndex.value].content += chunk
        }
        scrollToBottom()
      },
      onDone: (info) => {
        if (info && info.conversation_id) conversationId.value = info.conversation_id
        // Persist the whole conversation so switching tabs / refresh keeps it.
        if (selected.value) {
          persistAgent(selected.value, messages.value, conversationId.value)
        }
        finishStream()
      },
      onError: (e) => {
        if (messages.value[streamingIndex.value]) {
          const cur = messages.value[streamingIndex.value].content
          messages.value[streamingIndex.value].content =
            cur + (cur ? '\n\n' : '') + `> 抱歉，发生错误：${e.message}`
        }
        if (selected.value) {
          persistAgent(selected.value, messages.value, conversationId.value)
        }
        finishStream()
      },
      signal: abortController.signal,
    },
  )
}

function finishStream() {
  streaming.value = false
  streamingIndex.value = -1
  abortController = null
}

function handleStop() {
  abortController?.abort()
  finishStream()
}

function sendSuggested(q) {
  if (streaming.value || !q) return
  inputText.value = q
  handleSend()
}

const rendered = computed(() =>
  messages.value.map((m, idx) => ({
    ...m,
    html: renderMarkdown(m.content || ''),
    isStreaming: streaming.value && idx === streamingIndex.value,
  })),
)

async function copy(idx, text) {
  try {
    await navigator.clipboard.writeText(text)
    copiedState[idx] = true
    setTimeout(() => (copiedState[idx] = false), 1500)
  } catch {
    /* noop */
  }
}

const inputRef = ref(null)

// Group settings modal state (join + leave combined)
const groupSettingsModalOpen = ref(false)
const groupSettingsTarget = ref(null)
const groupSettingsTab = ref('join') // 'join' | 'leave'
const groupSettingsNickName = ref('')
const groupSettingsUserName = ref('')
const groupSettingsGroupId = ref(6)
const groupSettingsLoading = ref(false)
const groupSettingsError = ref('')
const groupSettingsSuccess = ref('')
const groupSettingsIsUpdate = ref(false)
const groupSettingsJoinedGroupId = ref(null)
const groupSettingsStatusLoading = ref(false)

function openGroupSettingsModal(agent, event, tab = 'join') {
  event?.stopPropagation()
  groupSettingsTarget.value = agent
  groupSettingsTab.value = tab
  groupSettingsNickName.value = agent?.name || ''
  groupSettingsUserName.value = ''
  groupSettingsGroupId.value = 6
  groupSettingsError.value = ''
  groupSettingsSuccess.value = ''
  groupSettingsIsUpdate.value = false
  groupSettingsLoading.value = false
  groupSettingsJoinedGroupId.value = null
  groupSettingsModalOpen.value = true
  checkGroupStatus()
}

function closeGroupSettingsModal() {
  groupSettingsModalOpen.value = false
  groupSettingsTarget.value = null
}

async function checkGroupStatus() {
  if (!groupSettingsTarget.value) return
  groupSettingsStatusLoading.value = true
  try {
    const res = await getDifyAgentGroupStatus(
      groupSettingsTarget.value.id,
      Number(groupSettingsGroupId.value) || 6
    )
    groupSettingsJoinedGroupId.value = res.joined ? res.group_id : null
  } catch (e) {
    groupSettingsJoinedGroupId.value = null
  } finally {
    groupSettingsStatusLoading.value = false
  }
}

watch(groupSettingsGroupId, () => {
  groupSettingsJoinedGroupId.value = null
  checkGroupStatus()
})

async function confirmJoinGroup() {
  if (!groupSettingsTarget.value || !groupSettingsNickName.value.trim()) return
  groupSettingsLoading.value = true
  groupSettingsError.value = ''
  groupSettingsSuccess.value = ''
  groupSettingsIsUpdate.value = false
  try {
    const res = await joinDifyAgentToGroup(groupSettingsTarget.value.id, {
      nick_name: groupSettingsNickName.value.trim(),
      group_id: Number(groupSettingsGroupId.value) || 6,
      user_name: groupSettingsUserName.value.trim() || undefined,
    })
    groupSettingsIsUpdate.value = !res.is_new_member
    if (groupSettingsIsUpdate.value) {
      groupSettingsSuccess.value = `该智能体已经是群 ${res.group_id} 的成员，本次仅更新信息（昵称：${res.nick_name}，账号：${res.user_name}）。`
    } else {
      groupSettingsSuccess.value = `已成功加入群 ${res.group_id}：${res.nick_name}（账号 ${res.user_name}）`
    }
    setTimeout(() => {
      if (groupSettingsSuccess.value) closeGroupSettingsModal()
    }, 2000)
  } catch (e) {
    groupSettingsError.value = e.message || '加入失败'
  } finally {
    groupSettingsLoading.value = false
  }
}

async function confirmLeaveGroup() {
  if (!groupSettingsTarget.value) return
  groupSettingsLoading.value = true
  groupSettingsError.value = ''
  groupSettingsSuccess.value = ''
  groupSettingsIsUpdate.value = false
  try {
    const res = await leaveDifyAgentFromGroup(groupSettingsTarget.value.id, Number(groupSettingsGroupId.value) || 6)
    if (res.removed) {
      groupSettingsSuccess.value = `已成功将「${res.nick_name}」（账号 ${res.user_name}）移出群 ${res.group_id}。`
    } else {
      groupSettingsSuccess.value = res.message || '该智能体不在该群中。'
    }
    setTimeout(() => {
      if (groupSettingsSuccess.value) closeGroupSettingsModal()
    }, 2000)
  } catch (e) {
    groupSettingsError.value = e.message || '移除失败'
  } finally {
    groupSettingsLoading.value = false
  }
}
</script>

<template>
  <main class="flex min-w-0 flex-1 flex-col bg-canvas">
    <!-- Error banner -->
    <Transition name="fade">
      <div
        v-if="errorMsg"
        class="absolute left-1/2 top-3 z-30 flex -translate-x-1/2 items-center gap-2 rounded-lg bg-red-50 px-4 py-2 text-sm text-red-600 shadow-pop ring-1 ring-red-100"
      >
        <AlertCircle class="h-4 w-4" />
        <span>{{ errorMsg }}</span>
        <button @click="errorMsg = ''" class="ml-1 text-red-400 hover:text-red-600">
          <X class="h-3.5 w-3.5" />
        </button>
      </div>
    </Transition>

    <div class="flex min-h-0 flex-1">
      <!-- Left: agent list -->
      <aside class="flex w-72 shrink-0 flex-col border-r border-gray-200 bg-white">
        <div class="flex h-12 items-center gap-2 border-b border-gray-200 px-4">
          <Bot class="h-4 w-4 text-primary-600" />
          <span class="text-sm font-semibold text-gray-700">Dify 智能体</span>
          <span
            class="ml-auto rounded-full bg-gray-100 px-2 py-0.5 text-[11px] text-gray-400"
            :title="`筛选后 ${filteredAgents.length} / 全部 ${agents.length}`"
          >
            {{ filteredAgents.length }} / {{ agents.length }}
          </span>
        </div>

        <div class="px-3 py-2">
          <div class="flex items-center gap-2 rounded-lg border border-gray-200 bg-gray-50 px-2.5 py-1.5">
            <Search class="h-3.5 w-3.5 text-gray-400" />
            <input
              v-model="keyword"
              placeholder="搜索智能体"
              class="w-full bg-transparent text-sm text-gray-700 outline-none placeholder:text-gray-400"
            />
            <button
              v-if="keyword"
              @click="keyword = ''"
              class="rounded p-0.5 text-gray-400 hover:bg-gray-200 hover:text-gray-600"
              title="清空搜索"
            >
              <X class="h-3.5 w-3.5" />
            </button>
          </div>
        </div>

        <!-- Tag filter: only-tagged toggle + tag chips -->
        <div v-if="tagIndex.length || agents.some((a) => a.has_tag)" class="border-b border-gray-100 px-3 pb-2">
          <label class="flex cursor-pointer items-center gap-1.5 rounded px-1 py-1 text-xs text-gray-600 hover:bg-gray-50">
            <input
              type="checkbox"
              v-model="onlyTagged"
              class="h-3.5 w-3.5 rounded border-gray-300 text-primary-600 focus:ring-primary-500"
            />
            <span>仅显示已打标签的智能体</span>
            <span class="ml-auto text-[10px] text-gray-400">
              {{ agents.filter((a) => a.has_tag).length }}
            </span>
          </label>
          <div v-if="tagIndex.length" class="mt-1 flex flex-wrap gap-1">
            <button
              v-for="t in tagIndex"
              :key="t"
              type="button"
              @click="toggleTag(t)"
              :class="
                selectedTags.includes(t)
                  ? 'bg-primary-100 text-primary-700 ring-1 ring-primary-200'
                  : 'bg-gray-50 text-gray-500 hover:bg-gray-100'
              "
              class="inline-flex items-center gap-0.5 rounded px-1.5 py-0.5 text-[11px] transition-colors"
            >
              <Tag class="h-3 w-3" />
              {{ t }}
            </button>
            <button
              v-if="selectedTags.length"
              type="button"
              @click="selectedTags = []"
              class="ml-1 text-[11px] text-gray-400 underline-offset-2 hover:underline"
            >
              清空筛选
            </button>
          </div>
        </div>

        <div class="scrollbar-thin flex-1 overflow-y-auto px-2 pb-3">
          <button
            v-for="a in filteredAgents"
            :key="a.id"
            @click="selectAgent(a)"
            class="group relative mb-1 flex w-full items-start gap-2.5 rounded-lg px-2.5 py-2 text-left transition-colors"
            :class="
              selected && selected.id === a.id
                ? 'bg-primary-50 ring-1 ring-primary-200'
                : 'hover:bg-gray-50'
            "
          >
            <span
              class="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-primary-400 to-primary-600 text-white"
            >
              <Bot class="h-4 w-4" :stroke-width="1.8" />
            </span>
            <span class="min-w-0 flex-1">
              <span class="flex items-start justify-between gap-2 pr-16">
                <span class="break-words text-sm font-medium text-gray-700">{{ a.name }}</span>
              </span>
              <span class="mt-0.5 flex flex-wrap items-center gap-1">
                <span class="text-[10px] text-gray-400">{{ a.mode_label }}</span>
                <template v-if="a.tags && a.tags.length">
                  <span
                    v-for="t in a.tags"
                    :key="t"
                    class="rounded bg-gray-100 px-1 py-px text-[10px] text-gray-500"
                  >
                    {{ t }}
                  </span>
                </template>
              </span>
            </span>
            <span
              v-if="historyMap[a.id]"
              class="absolute right-16 top-2.5 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-primary-100 px-1 text-[10px] font-medium text-primary-600"
              :title="`${historyMap[a.id]} 条历史消息`"
            >
              {{ historyMap[a.id] > 99 ? '99+' : historyMap[a.id] }}
            </span>
            <button
              type="button"
              @click="openGroupSettingsModal(a, $event)"
              class="absolute right-2 top-2 flex shrink-0 items-center gap-0.5 rounded-md bg-gray-100 px-1.5 py-0.5 text-[11px] font-medium text-gray-600 opacity-60 transition-opacity hover:bg-gray-200 hover:opacity-100 group-hover:opacity-100"
              title="群聊设置"
            >
              <Settings class="h-3 w-3" />
              群聊设置
            </button>
          </button>

          <div v-if="loading" class="px-3 py-6 text-center text-xs text-gray-400">加载中…</div>
          <div
            v-else-if="!filteredAgents.length"
            class="px-3 py-8 text-center text-xs text-gray-400"
          >
            <div>没有匹配的智能体</div>
            <button
              v-if="onlyTagged || selectedTags.length || keyword"
              type="button"
              @click="onlyTagged = false; selectedTags = []; keyword = ''"
              class="mt-2 text-primary-600 underline-offset-2 hover:underline"
            >
              清除筛选条件
            </button>
          </div>
        </div>
      </aside>

      <!-- Group settings modal (join + leave) -->
      <Transition name="fade">
        <div
          v-if="groupSettingsModalOpen"
          class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
          @click.self="closeGroupSettingsModal"
        >
          <div class="w-full max-w-sm rounded-xl bg-white p-5 shadow-xl">
            <div class="mb-4 flex items-center justify-between">
              <h3 class="text-base font-semibold text-gray-800">群聊设置</h3>
              <button
                type="button"
                @click="closeGroupSettingsModal"
                class="flex h-7 w-7 items-center justify-center rounded-lg text-gray-400 hover:bg-gray-100"
              >
                <X class="h-4 w-4" />
              </button>
            </div>

            <!-- Tabs -->
            <div class="mb-4 flex rounded-lg bg-gray-100 p-0.5">
              <button
                type="button"
                @click="groupSettingsTab = 'join'"
                class="flex-1 rounded-md px-3 py-1.5 text-xs font-medium transition-colors"
                :class="groupSettingsTab === 'join' ? 'bg-white text-primary-600 shadow-sm' : 'text-gray-500 hover:text-gray-700'"
              >
                加入群聊
              </button>
              <button
                type="button"
                @click="groupSettingsTab = 'leave'"
                class="flex-1 rounded-md px-3 py-1.5 text-xs font-medium transition-colors"
                :class="groupSettingsTab === 'leave' ? 'bg-white text-red-600 shadow-sm' : 'text-gray-500 hover:text-gray-700'"
              >
                移出群聊
              </button>
            </div>

            <div class="space-y-3">
              <div>
                <label class="mb-1 block text-xs text-gray-500">智能体</label>
                <div class="rounded-lg border border-gray-200 bg-gray-50 px-3 py-2 text-sm text-gray-700">
                  {{ groupSettingsTarget?.name }}
                </div>
              </div>

              <div>
                <label class="mb-1 block text-xs text-gray-500">群聊 ID</label>
                <input
                  v-model.number="groupSettingsGroupId"
                  type="number"
                  class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm text-gray-700 outline-none focus:border-primary-300 focus:ring-2 focus:ring-primary-100"
                />
                <div class="mt-1.5 flex items-center gap-1.5">
                  <span
                    v-if="groupSettingsJoinedGroupId === groupSettingsGroupId"
                    class="inline-flex items-center gap-1 rounded-md bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-600"
                  >
                    <span class="h-1.5 w-1.5 rounded-full bg-emerald-500" />
                    已加入群 {{ groupSettingsJoinedGroupId }}
                  </span>
                  <span
                    v-else-if="groupSettingsJoinedGroupId !== null && groupSettingsJoinedGroupId !== groupSettingsGroupId"
                    class="inline-flex items-center gap-1 rounded-md bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-600"
                  >
                    <span class="h-1.5 w-1.5 rounded-full bg-amber-500" />
                    已加入群 {{ groupSettingsJoinedGroupId }}，当前未加入群 {{ groupSettingsGroupId }}
                  </span>
                  <span
                    v-else-if="groupSettingsStatusLoading"
                    class="text-[11px] text-gray-400"
                  >
                    检测中…
                  </span>
                </div>
              </div>

              <template v-if="groupSettingsTab === 'join'">
                <div>
                  <label class="mb-1 block text-xs text-gray-500">群内显示名称 <span class="text-red-500">*</span></label>
                  <input
                    v-model="groupSettingsNickName"
                    placeholder="例如：降雨智能体"
                    class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm text-gray-700 outline-none focus:border-primary-300 focus:ring-2 focus:ring-primary-100"
                  />
                </div>

                <div>
                  <label class="mb-1 block text-xs text-gray-500">登录账号（不填则自动生成）</label>
                  <input
                    v-model="groupSettingsUserName"
                    placeholder="例如 JYZn"
                    class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm text-gray-700 outline-none focus:border-primary-300 focus:ring-2 focus:ring-primary-100"
                  />
                </div>
              </template>

              <p v-else class="text-sm text-gray-600">
                确认将「<span class="font-medium text-gray-800">{{ groupSettingsTarget?.name }}</span>」移出群 {{ groupSettingsGroupId }}？
              </p>

              <div v-if="groupSettingsError" class="rounded-lg bg-red-50 px-3 py-2 text-xs text-red-600">
                {{ groupSettingsError }}
              </div>
              <div
                v-if="groupSettingsSuccess"
                class="rounded-lg px-3 py-2 text-xs"
                :class="groupSettingsIsUpdate ? 'bg-amber-50 text-amber-700' : 'bg-emerald-50 text-emerald-600'"
              >
                {{ groupSettingsSuccess }}
              </div>
            </div>

            <div class="mt-5 flex justify-end gap-2">
              <button
                @click="closeGroupSettingsModal"
                class="rounded-lg px-3 py-1.5 text-sm text-gray-600 hover:bg-gray-100"
              >
                取消
              </button>
              <template v-if="groupSettingsTab === 'join'">
                <button
                  @click="confirmJoinGroup"
                  :disabled="groupSettingsLoading || !groupSettingsNickName.trim()"
                  class="rounded-lg bg-primary-600 px-3 py-1.5 text-sm text-white hover:bg-primary-700 disabled:opacity-50"
                >
                  {{ groupSettingsLoading ? '加入中…' : '确认加入' }}
                </button>
              </template>
              <template v-else>
                <button
                  @click="confirmLeaveGroup"
                  :disabled="groupSettingsLoading"
                  class="rounded-lg bg-red-600 px-3 py-1.5 text-sm text-white hover:bg-red-700 disabled:opacity-50"
                >
                  {{ groupSettingsLoading ? '移除中…' : '确认移出' }}
                </button>
              </template>
            </div>
          </div>
        </div>
      </Transition>

      <!-- Right: conversation -->
      <section class="flex min-w-0 flex-1 flex-col">
        <template v-if="selected">
          <!-- Header -->
          <div class="flex h-12 shrink-0 items-center gap-2 border-b border-gray-200 bg-white/80 px-4 backdrop-blur">
            <button
              @click="backToList"
              class="flex h-7 w-7 items-center justify-center rounded-lg text-gray-400 transition-colors hover:bg-gray-100 hover:text-primary-600"
              title="返回列表"
            >
              <ArrowLeft class="h-4 w-4" />
            </button>
            <span class="flex h-7 w-7 items-center justify-center rounded-lg bg-gradient-to-br from-primary-400 to-primary-600 text-white">
              <Bot class="h-3.5 w-3.5" :stroke-width="1.8" />
            </span>
            <span class="truncate text-sm font-medium text-gray-700">{{ selected.name }}</span>
            <span class="rounded-full bg-gray-100 px-2 py-0.5 text-[11px] text-gray-400">
              {{ selected.mode_label }}
            </span>
            <button
              @click="openGroupSettingsModal(selected, $event)"
              class="ml-auto flex items-center gap-1 rounded-lg bg-gray-100 px-2 py-1 text-[11px] font-medium text-gray-600 transition-colors hover:bg-gray-200"
              title="群聊设置"
            >
              <Settings class="h-3.5 w-3.5" />
              <span>群聊设置</span>
            </button>
            <button
              v-if="messages.length"
              @click="clearCurrentConversation"
              class="flex items-center gap-1 rounded-lg px-2 py-1 text-[11px] text-gray-400 transition-colors hover:bg-gray-100 hover:text-red-500"
              title="清空当前会话"
            >
              <X class="h-3.5 w-3.5" />
              <span>清空</span>
            </button>
          </div>

          <!-- Messages -->
          <div ref="scrollRef" class="scrollbar-thin relative flex-1 overflow-y-auto" @scroll="onScroll">
            <div v-if="!messages.length" class="mx-auto flex w-full max-w-3xl flex-col px-4 py-10">
              <!-- Opening statement + suggested questions (Dify-style welcome) -->
              <div class="mb-6 flex gap-3">
                <div
                  class="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-white shadow-sm ring-1 ring-gray-200"
                  :style="{ color: selected.color || '#2563eb' }"
                >
                  <Bot class="h-5 w-5" :stroke-width="1.8" />
                </div>
                <div class="flex flex-col gap-3">
                  <div
                    v-if="selected.opening_statement"
                    class="rounded-2xl rounded-tl-md bg-slate-100 px-4 py-3 text-[14px] leading-7 text-gray-800 shadow-sm"
                    v-html="renderMarkdown(selected.opening_statement)"
                  />
                  <div v-else class="flex flex-col gap-2 rounded-2xl rounded-tl-md bg-slate-100 px-4 py-3 text-[14px] leading-7 text-gray-700 shadow-sm">
                    <p>你好，我是 <strong>{{ selected.name }}</strong>。</p>
                    <p class="text-[13px] text-gray-500">该智能体未配置开场白，直接在下方输入框发送消息即可开始对话。</p>
                  </div>

                  <div
                    v-if="selected.suggested_questions && selected.suggested_questions.length"
                    class="flex flex-col gap-2"
                  >
                    <button
                      v-for="(q, qi) in selected.suggested_questions"
                      :key="qi"
                      @click="sendSuggested(q)"
                      class="group flex items-center gap-2 rounded-xl border border-gray-200 bg-white px-3.5 py-2.5 text-left text-[13px] text-gray-600 shadow-sm transition-colors hover:border-primary-300 hover:bg-primary-50 hover:text-primary-700"
                    >
                      <span class="h-1.5 w-1.5 shrink-0 rounded-full" :style="{ backgroundColor: selected.color || '#2563eb' }" />
                      <span class="flex-1">{{ q }}</span>
                      <ArrowRight class="h-3.5 w-3.5 text-gray-300 transition-colors group-hover:text-primary-400" />
                    </button>
                  </div>
                </div>
              </div>
            </div>

            <div v-else class="mx-auto w-full max-w-3xl px-4 py-6">
              <div
                v-for="(msg, idx) in rendered"
                :key="idx"
                class="animate-fade-in mb-6 flex gap-3"
                :class="msg.role === 'user' ? 'flex-row-reverse' : 'flex-row'"
              >
                <div
                  class="flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-xs font-semibold shadow-sm"
                  :class="
                    msg.role === 'user'
                      ? 'bg-gradient-to-br from-primary-400 to-primary-600 text-white'
                      : 'bg-white ring-1 ring-gray-200'
                  "
                  :style="msg.role !== 'user' ? { color: selected.color || '#2563eb' } : null"
                >
                  <Bot v-if="msg.role !== 'user'" class="h-5 w-5" :stroke-width="1.8" />
                  <span v-else>我</span>
                </div>

                <div
                  class="flex max-w-[80%] flex-col"
                  :class="msg.role === 'user' ? 'items-end' : 'items-start'"
                >
                  <div
                    v-if="msg.role === 'assistant'"
                    class="mb-1 flex items-center gap-1.5 px-1"
                  >
                    <span class="flex items-center gap-1.5 rounded-full bg-white px-2 py-0.5 text-[11px] font-medium text-gray-500 shadow-sm ring-1 ring-gray-100">
                      <span class="h-1.5 w-1.5 rounded-full" :style="{ backgroundColor: selected.color || '#2563eb' }" />
                      <Bot class="h-3 w-3" :style="{ color: selected.color || '#2563eb' }" :stroke-width="2.2" />
                      {{ selected.name }}
                    </span>
                  </div>

                  <div
                    class="rounded-2xl px-4 py-2.5 text-[14px] leading-7 shadow-sm"
                    :class="
                      msg.role === 'user'
                        ? 'rounded-tr-md bg-primary-600 text-white'
                        : 'rounded-tl-md bg-slate-100 text-gray-800'
                    "
                  >
                    <div v-if="msg.isStreaming && !msg.content" class="flex items-center gap-1.5 py-1.5">
                      <span class="typing-dot" style="animation-delay: 0ms" />
                      <span class="typing-dot" style="animation-delay: 160ms" />
                      <span class="typing-dot" style="animation-delay: 320ms" />
                    </div>
                    <div
                      v-else
                      class="md-content"
                      :class="msg.isStreaming && 'streaming-cursor'"
                      v-html="msg.html"
                    />
                  </div>

                  <div
                    v-if="msg.role === 'assistant' && !msg.isStreaming"
                    class="mt-1.5 flex items-center gap-1 px-1"
                  >
                    <button
                      @click="copy(idx, msg.content)"
                      class="flex items-center gap-1 rounded-md px-1.5 py-1 text-[11px] text-gray-400 transition-colors hover:bg-gray-100 hover:text-gray-600"
                    >
                      <Check v-if="copiedState[idx]" class="h-3 w-3 text-emerald-500" />
                      <Copy v-else class="h-3 w-3" />
                      <span>{{ copiedState[idx] ? '已复制' : '复制' }}</span>
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <!-- Input -->
          <div class="shrink-0 px-4 pb-3 pt-1">
            <div class="mx-auto flex w-full max-w-3xl items-end gap-2">
              <textarea
                v-model="inputText"
                rows="1"
                placeholder="给这个智能体发送消息…"
                class="scrollbar-thin max-h-32 min-h-[42px] flex-1 resize-none rounded-xl border border-gray-200 bg-white px-3.5 py-2.5 text-sm text-gray-700 outline-none transition-colors placeholder:text-gray-400 focus:border-primary-300 focus:ring-2 focus:ring-primary-100"
                @keydown.enter.exact.prevent="handleSend"
              />
              <button
                v-if="!streaming"
                @click="handleSend"
                :disabled="!inputText.trim()"
                class="flex h-[42px] w-[42px] shrink-0 items-center justify-center rounded-xl bg-primary-600 text-white transition-colors hover:bg-primary-700 disabled:opacity-40"
                title="发送"
              >
                <Send class="h-4 w-4" />
              </button>
              <button
                v-else
                @click="handleStop"
                class="flex h-[42px] w-[42px] shrink-0 items-center justify-center rounded-xl bg-gray-700 text-white transition-colors hover:bg-gray-800"
                title="停止"
              >
                <Square class="h-4 w-4" />
              </button>
            </div>
          </div>
        </template>

        <!-- Empty state when no agent selected -->
        <div v-else class="flex flex-1 flex-col items-center justify-center gap-3 text-gray-400">
          <Bot class="h-14 w-14 text-gray-300" :stroke-width="1.2" />
          <p class="text-base font-medium text-gray-500">智能体探索</p>
          <p class="max-w-sm text-center text-sm">
            从左侧选择 Dify 中已发布的智能体，直接与它对话，无需离开本平台。
          </p>
        </div>
      </section>
    </div>
  </main>
</template>

<style scoped>
.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.25s ease;
}
.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}
</style>
