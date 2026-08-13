<script setup>
import { ref, computed, nextTick, watch } from 'vue'
import {
  Plus,
  PanelLeftOpen,
  AlertCircle,
  X,
  PanelRightOpen,
  PanelRightClose,
} from 'lucide-vue-next'
import {
  store,
  hasMessages,
  appTitle,
  appSubtitle,
  createNewConversation,
  loadConversations,
  showError,
  toggleSidebar,
  toggleAgentPanel,
  currentAgentResolved,
  getAgentById,
  setConversationAgent,
  models,
} from '../store'
import { streamChat } from '../api'
import WelcomeScreen from './WelcomeScreen.vue'
import MessageList from './MessageList.vue'
import ChatInput from './ChatInput.vue'

const scrollRef = ref(null)
const inputRef = ref(null)
const streaming = ref(false)
const streamingIndex = ref(-1)
const stickToBottom = ref(true)
let abortController = null

const messages = computed(() => store.activeConversation?.messages || [])
const showWelcome = computed(() => messages.value.length === 0)
const conversationTitle = computed(() => store.activeConversation?.title || appTitle.value)
const conversationAgentId = computed(() => store.activeConversation?.agent_id || null)
const selectedModelDisplay = computed(() => {
  const m = models.value.find((x) => x.id === store.selectedModel)
  return m ? m.name : store.selectedModel || 'qwen3.6-27b'
})

function onScroll() {
  const el = scrollRef.value
  if (!el) return
  stickToBottom.value = el.scrollHeight - el.scrollTop - el.clientHeight < 120
}

function scrollToBottom(force = false) {
  nextTick(() => {
    const el = scrollRef.value
    if (!el) return
    if (force || stickToBottom.value) {
      el.scrollTop = el.scrollHeight
    }
  })
}

watch(
  () => messages.value.length,
  () => scrollToBottom(true),
)

/** Determine the agent to use for a new message. Priority:
 *  1) currently selected agent in the input
 *  2) the conversation's bound agent
 *  3) null (backend will use default) */
function resolveAgentId() {
  const a = currentAgentResolved.value
  if (a && !a.is_system) return a.id
  if (conversationAgentId.value) return conversationAgentId.value
  // For the system agent, send its id only if the backend expects it.
  if (a && a.is_system) return a.id
  return null
}

async function ensureConversation(firstMessage) {
  if (store.activeConversation) return store.activeConversation
  const title = firstMessage ? firstMessage.slice(0, 24) : '新对话'
  const agentId = resolveAgentId()
  const conv = await createNewConversation({ title, agent_id: agentId })
  if (!conv) return null
  store.activeConversation = {
    id: conv.id,
    title: conv.title || title,
    messages: [],
    agent_id: conv.agent_id || agentId || null,
  }
  store.activeConversationId = conv.id
  return store.activeConversation
}

async function handleSend(text) {
  if (!text || !text.trim() || streaming.value) return

  const conv = await ensureConversation(text)
  if (!conv) {
    showError('无法创建会话')
    return
  }

  // Push user message
  conv.messages.push({
    role: 'user',
    content: text,
    created_at: new Date().toISOString(),
  })

  // Push assistant placeholder
  conv.messages.push({
    role: 'assistant',
    content: '',
    created_at: new Date().toISOString(),
    agent_id: resolveAgentId(),
  })
  streamingIndex.value = conv.messages.length - 1
  streaming.value = true
  stickToBottom.value = true
  scrollToBottom(true)

  await runStream(conv.id, text, streamingIndex.value)
}

async function runStream(conversationId, message, idx) {
  abortController = new AbortController()
  const agentId = resolveAgentId()
  const model = store.selectedModel || null

  await streamChat(
    { conversation_id: conversationId, message, agent_id: agentId, model },
    {
      onAgentInfo: (info) => {
        if (store.activeConversation?.messages[idx]) {
          const m = store.activeConversation.messages[idx]
          m.agent_name = info.agent_name
          m.agent_type = info.agent_type
          // resolve a color from known agents when possible
          const known = store.agents.find(
            (a) => a.name === info.agent_name,
          )
          if (known) m.agent_color = known.color
        }
      },
      onChunk: (chunk) => {
        if (store.activeConversation?.messages[idx]) {
          store.activeConversation.messages[idx].content += chunk
        }
        scrollToBottom()
      },
      onDone: () => {
        finishStream()
        loadConversations()
      },
      onError: (e) => {
        if (store.activeConversation?.messages[idx]) {
          const cur = store.activeConversation.messages[idx].content
          store.activeConversation.messages[idx].content =
            cur + (cur ? '\n\n' : '') + `> 抱歉，发生错误：${e.message}`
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
  if (abortController) {
    abortController.abort()
  }
  finishStream()
}

async function handleRegenerate() {
  if (streaming.value || !store.activeConversation) return
  const msgs = store.activeConversation.messages
  let lastUserIdx = -1
  for (let i = msgs.length - 1; i >= 0; i--) {
    if (msgs[i].role === 'user') {
      lastUserIdx = i
      break
    }
  }
  if (lastUserIdx === -1) return
  const userMsg = msgs[lastUserIdx].content

  store.activeConversation.messages.splice(lastUserIdx + 1)
  store.activeConversation.messages.push({
    role: 'assistant',
    content: '',
    created_at: new Date().toISOString(),
    agent_id: resolveAgentId(),
  })
  streamingIndex.value = store.activeConversation.messages.length - 1
  streaming.value = true
  scrollToBottom(true)

  await runStream(store.activeConversation.id, userMsg, streamingIndex.value)
}

function handleQuickAction(action) {
  const prompt = action.prompt || action.label
  const agentId = action.agentId || null
  // Force the Hermes system agent for capability cards.
  if (agentId) {
    store.currentAgent = null
  }
  handleSend(prompt)
}

async function startNewChat() {
  const conv = await createNewConversation({ agent_id: resolveAgentId() })
  if (conv) {
    store.activeConversation = {
      id: conv.id,
      title: conv.title || '新对话',
      messages: [],
      agent_id: conv.agent_id || null,
    }
    store.activeConversationId = conv.id
  } else {
    store.activeConversation = null
    store.activeConversationId = null
  }
  nextTick(() => inputRef.value?.focus?.())
}

function onInputSelectAgent(agent) {
  // If a conversation is active, bind the agent to it as well.
  if (store.activeConversation?.id) {
    setConversationAgent(store.activeConversation.id, agent.id)
  }
}

watch(showWelcome, (val) => {
  if (val) nextTick(() => inputRef.value?.focus?.())
})

/** Auto-send a prompt queued by sidebar quick entries (技能 / 定时任务). */
watch(
  () => store.pendingPrompt,
  (prompt) => {
    if (prompt && !streaming.value) {
      store.pendingPrompt = null
      handleSend(prompt)
    }
  },
)

</script>

<template>
  <main class="relative flex min-w-0 flex-1 flex-col bg-canvas">
    <!-- Error banner -->
    <Transition name="fade">
      <div
        v-if="store.error"
        class="absolute left-1/2 top-3 z-30 flex -translate-x-1/2 items-center gap-2 rounded-lg bg-red-50 px-4 py-2 text-sm text-red-600 shadow-pop ring-1 ring-red-100"
      >
        <AlertCircle class="h-4 w-4" />
        <span>{{ store.error }}</span>
        <button @click="store.error = null" class="ml-1 text-red-400 hover:text-red-600">
          <X class="h-3.5 w-3.5" />
        </button>
      </div>
    </Transition>

    <!-- Expand sidebar button (when collapsed) -->
    <button
      v-if="store.sidebarCollapsed"
      @click="toggleSidebar"
      class="absolute left-3 top-3 z-20 flex h-8 w-8 items-center justify-center rounded-lg border border-gray-200 bg-white text-gray-500 shadow-sm transition-colors hover:text-primary-600"
      title="展开侧边栏"
    >
      <PanelLeftOpen class="h-4 w-4" />
    </button>

    <!-- Conversation header (only when messages exist) -->
    <div
      v-if="!showWelcome"
      class="flex h-12 shrink-0 items-center justify-between border-b border-gray-200 bg-white/80 px-4 backdrop-blur"
      :class="store.sidebarCollapsed ? 'pl-14' : ''"
    >
      <div class="flex min-w-0 items-center gap-2">
        <span class="truncate text-sm font-medium text-gray-700">{{ conversationTitle }}</span>
        <span class="shrink-0 rounded-full bg-gray-100 px-2 py-0.5 text-[11px] text-gray-400">
          {{ messages.length }} 条消息
        </span>
      </div>
      <div class="flex items-center gap-2">
        <!-- Toggle agent panel -->
        <button
          @click="toggleAgentPanel()"
          class="flex items-center gap-1 rounded-lg border border-gray-200 bg-white px-2 py-1 text-xs text-gray-500 transition-colors hover:border-primary-300 hover:text-primary-600"
          :class="store.showAgentPanel && 'border-primary-300 text-primary-600'"
          :title="store.showAgentPanel ? '关闭智能体面板' : '打开智能体面板'"
        >
          <component :is="store.showAgentPanel ? PanelRightClose : PanelRightOpen" class="h-3.5 w-3.5" />
          <span class="hidden sm:inline">智能体</span>
        </button>
        <button
          @click="startNewChat"
          class="flex items-center gap-1 rounded-lg border border-gray-200 bg-white px-2.5 py-1 text-xs text-gray-500 transition-colors hover:border-primary-300 hover:text-primary-600"
        >
          <Plus class="h-3.5 w-3.5" />
          <span>新对话</span>
        </button>
      </div>
    </div>

    <!-- Messages / Welcome -->
    <div ref="scrollRef" class="scrollbar-thin relative flex-1 overflow-y-auto" @scroll="onScroll">
      <WelcomeScreen v-if="showWelcome" @quick-action="handleQuickAction" />
      <MessageList
        v-else
        :messages="messages"
        :streaming="streaming"
        :streaming-index="streamingIndex"
        :conversation-agent-id="conversationAgentId"
        @regenerate="handleRegenerate"
      />
    </div>

    <!-- Input area -->
    <div class="shrink-0 px-4 pb-3 pt-1">
      <div class="mx-auto w-full max-w-3xl">
        <ChatInput
          ref="inputRef"
          :loading="streaming"
          @send="handleSend"
          @stop="handleStop"
          @select-agent="onInputSelectAgent"
        />
        <div class="mt-2 flex items-center justify-center gap-2 text-[11px] text-gray-400">
          <span>Hermes AI 生成结果可能包含错误，请核实重要信息。</span>
          <span class="text-gray-300">·</span>
          <span>LLM: {{ selectedModelDisplay }}</span>
        </div>
      </div>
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
