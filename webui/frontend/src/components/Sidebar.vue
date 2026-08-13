<script setup>
import { ref, computed } from 'vue'
import {
  Plus,
  Search,
  ChevronLeft,
  MessageSquareText,
  Trash2,
  LogOut,
  Sparkles,
  Clock,
  Bot,
  ListTree,
  Cpu,
} from 'lucide-vue-next'
import {
  store,
  removeConversation,
  formatTime,
  toggleSidebar,
  getAgentById,
  doLogout,
} from '../store'

const emit = defineEmits(['new-conversation', 'select', 'navigate'])

const search = ref('')

const filteredConversations = computed(() => {
  const kw = search.value.trim().toLowerCase()
  if (!kw) return store.conversations
  return store.conversations.filter((c) =>
    (c.title || '新对话').toLowerCase().includes(kw),
  )
})

const userInitial = computed(() => {
  const name = store.user?.name || store.user?.email || 'U'
  return String(name).charAt(0).toUpperCase()
})

const displayName = computed(() => store.user?.name || store.user?.email || 'admin')

/** Navigation items for the left rail (excluding 新建任务 which is a button). */
const navItems = [
  { key: 'skills', label: '技能', icon: Sparkles },
  { key: 'automations', label: '自动化', icon: Clock },
  { key: 'conversations', label: '会话', icon: ListTree },
  { key: 'explore', label: '智能体探索', icon: Bot },
  { key: 'models', label: '模型管理', icon: Cpu },
]

/** Agent badge shown for a conversation; returns null when it's the default Hermes. */
function convAgent(conv) {
  if (!conv.agent_id && !conv.agent_name) return null
  const agent = getAgentById(conv.agent_id)
  if (agent.is_system && !conv.agent_name) return null
  const name = conv.agent_name || agent.name
  const color = agent.color || '#2563eb'
  return { name, color }
}

async function handleNew() {
  emit('new-conversation')
}

async function handleSelect(id) {
  emit('select', id)
}

function handleNav(key) {
  emit('navigate', key)
}

async function handleDelete(e, id) {
  e.stopPropagation()
  await removeConversation(id)
}

async function handleLogout() {
  await doLogout()
}
</script>

<template>
  <aside
    class="flex h-full shrink-0 flex-col border-r border-gray-200 bg-canvas transition-[width,opacity] duration-300 ease-in-out"
    :class="
      store.sidebarCollapsed
        ? 'w-0 overflow-hidden border-r-0 opacity-0'
        : 'w-[260px] opacity-100'
    "
  >
    <!-- New task / conversation button -->
    <div class="px-3 pt-3">
      <button
        @click="handleNew"
        class="flex w-full items-center gap-2 rounded-lg bg-primary-600 px-3 py-2.5 text-sm font-medium text-white shadow-sm transition-all hover:bg-primary-700 active:scale-[0.99]"
      >
        <Plus class="h-4 w-4" :stroke-width="2.5" />
        <span>新建任务</span>
      </button>
    </div>

    <!-- Nav items -->
    <div class="px-3 pt-2">
      <button
        v-for="item in navItems"
        :key="item.key"
        @click="handleNav(item.key)"
        class="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors"
        :class="
          store.activeNav === item.key
            ? 'bg-primary-50 text-primary-700'
            : 'text-gray-700 hover:bg-white'
        "
      >
        <component
          :is="item.icon"
          class="h-4 w-4 shrink-0"
          :class="store.activeNav === item.key ? 'text-primary-600' : 'text-gray-400'"
          :stroke-width="2.2"
        />
        <span>{{ item.label }}</span>
      </button>
    </div>

    <!-- Divider -->
    <div class="mx-3 my-3 border-t border-gray-200/70" />

    <!-- History header + search -->
    <div class="px-3">
      <div class="mb-2 flex items-center justify-between">
        <span class="text-xs font-semibold text-gray-500">历史聊天记录</span>
        <span class="text-[11px] text-gray-400">{{ filteredConversations.length }}</span>
      </div>
      <div class="relative mb-2">
        <Search class="absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-gray-400" />
        <input
          v-model="search"
          type="text"
          placeholder="搜索对话"
          class="w-full rounded-lg border border-gray-200 bg-white py-1.5 pl-8 pr-2.5 text-[13px] text-gray-700 outline-none transition-colors placeholder:text-gray-400 focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
        />
      </div>
    </div>

    <!-- Conversation list -->
    <div class="scrollbar-thin flex-1 overflow-y-auto px-3 pb-2">
      <div v-if="store.conversationsLoading" class="space-y-1.5 py-2">
        <div
          v-for="n in 5"
          :key="n"
          class="h-11 animate-pulse rounded-lg bg-gray-200/60"
        />
      </div>

      <div
        v-else-if="filteredConversations.length === 0"
        class="flex flex-col items-center justify-center py-8 text-center"
      >
        <MessageSquareText class="mb-2 h-7 w-7 text-gray-300" />
        <p class="text-xs text-gray-400">暂无聊天记录</p>
      </div>

      <ul v-else class="space-y-1">
        <li v-for="conv in filteredConversations" :key="conv.id">
          <button
            @click="handleSelect(conv.id)"
            class="group relative flex w-full items-start gap-2.5 overflow-hidden rounded-lg px-2.5 py-2 text-left transition-colors"
            :class="
              store.activeConversationId === conv.id
                ? 'bg-primary-50'
                : 'hover:bg-white'
            "
          >
            <span
              v-if="store.activeConversationId === conv.id"
              class="absolute inset-y-1 left-0 w-[3px] rounded-full bg-primary-600"
            />
            <MessageSquareText
              class="mt-0.5 h-4 w-4 shrink-0"
              :class="
                store.activeConversationId === conv.id
                  ? 'text-primary-600'
                  : 'text-gray-400'
              "
            />
            <div class="min-w-0 flex-1">
              <p
                class="truncate text-[13px] font-medium"
                :class="
                  store.activeConversationId === conv.id
                    ? 'text-primary-700'
                    : 'text-gray-700'
                "
              >
                {{ conv.title || '新对话' }}
              </p>
              <div class="mt-0.5 flex items-center gap-1.5">
                <span class="text-[11px] text-gray-400">
                  {{ formatTime(conv.updated_at || conv.created_at) }}
                </span>
                <span
                  v-if="convAgent(conv)"
                  class="flex items-center gap-1 text-[11px] text-gray-400"
                >
                  <span>·</span>
                  <span
                    class="h-1.5 w-1.5 rounded-full"
                    :style="{ backgroundColor: convAgent(conv).color }"
                  />
                  <span class="max-w-[60px] truncate">{{ convAgent(conv).name }}</span>
                </span>
              </div>
            </div>
            <span
              @click="handleDelete($event, conv.id)"
              class="absolute right-1.5 top-1.5 hidden rounded p-1 text-gray-400 transition-colors hover:bg-gray-200 hover:text-red-500 group-hover:block"
              title="删除对话"
            >
              <Trash2 class="h-3.5 w-3.5" />
            </span>
          </button>
        </li>
      </ul>
    </div>

    <!-- Bottom user bar -->
    <div class="border-t border-gray-200/70 bg-white/60 p-3">
      <div class="flex items-center gap-2.5">
        <div
          class="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-amber-300 to-amber-500 text-xs font-semibold text-white shadow-sm"
        >
          {{ userInitial }}
        </div>
        <div class="min-w-0 flex-1">
          <p class="truncate text-[13px] font-medium text-gray-700">{{ displayName }}</p>
          <p class="text-[11px] text-gray-400">在线</p>
        </div>
        <button
          @click="handleLogout"
          class="rounded-md p-1.5 text-gray-400 transition-colors hover:bg-gray-100 hover:text-gray-600"
          title="退出登录"
        >
          <LogOut class="h-4 w-4" />
        </button>
        <button
          @click="toggleSidebar"
          class="rounded-md p-1.5 text-gray-400 transition-colors hover:bg-gray-100 hover:text-gray-600"
          title="收起侧边栏"
        >
          <ChevronLeft class="h-4 w-4" />
        </button>
      </div>
    </div>
  </aside>
</template>
