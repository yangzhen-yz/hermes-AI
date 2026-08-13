<script setup>
import { ref, nextTick, computed, watch, onMounted, onBeforeUnmount } from 'vue'
import { Send, ChevronDown, Check, Square, Cloud, Star } from 'lucide-vue-next'
import {
  store,
  models,
  allAgents,
  currentAgentResolved,
  selectAgent,
  selectModel,
} from '../store'

const props = defineProps({
  loading: { type: Boolean, default: false },
  disabled: { type: Boolean, default: false },
})

const emit = defineEmits(['send', 'stop', 'select-agent'])

const text = ref('')
const textareaRef = ref(null)
const modelDropdown = ref(false)

/* ---------------- @ mention ---------------- */
const showMention = ref(false)
const mentionIndex = ref(-1) // active highlight in the dropdown
const mentionStart = ref(-1) // cursor position where "@" was typed
const mentionQuery = ref('')

const mentionAgents = computed(() => {
  const q = mentionQuery.value.toLowerCase().trim()
  const list = allAgents.value
  if (!q) return list
  return list.filter(
    (a) => (a.name || '').toLowerCase().includes(q) || (a.description || '').toLowerCase().includes(q),
  )
})

function checkMention() {
  const el = textareaRef.value
  if (!el) return
  const pos = el.selectionStart
  const before = text.value.slice(0, pos)
  // Find the last "@" that is either at start or preceded by whitespace.
  const atMatch = before.match(/(?:^|\s)@([^\s@]*)$/)
  if (atMatch) {
    mentionStart.value = before.lastIndexOf('@')
    mentionQuery.value = atMatch[1]
    showMention.value = true
    mentionIndex.value = mentionAgents.value.length ? 0 : -1
  } else {
    showMention.value = false
    mentionStart.value = -1
    mentionQuery.value = ''
  }
}

function pickMention(agent) {
  const el = textareaRef.value
  if (!el || mentionStart.value < 0) return
  const before = text.value.slice(0, mentionStart.value)
  const after = text.value.slice(el.selectionStart)
  const insert = `@${agent.name} `
  text.value = before + insert + after
  showMention.value = false
  mentionStart.value = -1
  // Move caret to end of inserted text
  nextTick(() => {
    const caret = (before + insert).length
    el.focus()
    el.setSelectionRange(caret, caret)
    autoGrow()
  })
}

function moveMention(dir) {
  if (!showMention.value || !mentionAgents.value.length) return
  const len = mentionAgents.value.length
  mentionIndex.value = (mentionIndex.value + dir + len) % len
}

/* ---------------- textarea behaviour ---------------- */

const canSend = computed(() => text.value.trim().length > 0 && !props.loading)
const hasText = computed(() => text.value.trim().length > 0)

const selectedModelName = computed(() => {
  const m = models.value.find((m) => m.id === store.selectedModel)
  return m ? m.name : store.selectedModel || '选择模型'
})

const groupedModels = computed(() => {
  const map = {}
  for (const m of models.value) {
    const group = m.provider_name || m.provider_id || '默认'
    if (!map[group]) map[group] = []
    map[group].push(m)
  }
  return Object.entries(map)
})

const agent = computed(() => currentAgentResolved.value)

function autoGrow() {
  const el = textareaRef.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = Math.min(el.scrollHeight, 120) + 'px'
}

watch(text, () => {
  nextTick(autoGrow)
})

function handleInput() {
  autoGrow()
  checkMention()
}

function onKeyDown(e) {
  // Mention navigation takes priority when the popover is open
  if (showMention.value) {
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      moveMention(1)
      return
    }
    if (e.key === 'ArrowUp') {
      e.preventDefault()
      moveMention(-1)
      return
    }
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
      e.preventDefault()
      const idx = mentionIndex.value
      if (idx >= 0 && mentionAgents.value[idx]) {
        pickMention(mentionAgents.value[idx])
      } else if (mentionAgents.value.length) {
        pickMention(mentionAgents.value[0])
      }
      return
    }
    if (e.key === 'Escape') {
      showMention.value = false
      return
    }
  }

  // Enter to send, Shift+Enter for newline
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
    e.preventDefault()
    submit()
  }
}

function submit() {
  if (props.loading) {
    emit('stop')
    return
  }
  if (!hasText.value) return
  const msg = text.value.trim()
  emit('send', msg)
  text.value = ''
  showMention.value = false
  nextTick(() => {
    autoGrow()
    textareaRef.value?.focus()
  })
}

/* ---------------- model + agent selectors ---------------- */

function pickModel(id) {
  selectModel(id)
  modelDropdown.value = false
}

const agentDropdown = ref(false)

function pickAgent(a) {
  selectAgent(a)
  agentDropdown.value = false
  emit('select-agent', a)
}

/* close popovers on outside click */
function onDocClick(e) {
  if (!textareaRef.value) return
  if (showMention.value && !e.target.closest('[data-mention]')) {
    showMention.value = false
  }
}

onMounted(() => document.addEventListener('click', onDocClick))
onBeforeUnmount(() => document.removeEventListener('click', onDocClick))

defineExpose({
  focus: () => textareaRef.value?.focus(),
  setText: (val) => {
    text.value = val
    nextTick(autoGrow)
  },
})
</script>

<template>
  <div class="relative">
    <!-- @ mention dropdown -->
    <div v-if="showMention" data-mention class="absolute bottom-full left-0 z-30 mb-2 w-72 overflow-hidden rounded-xl border border-gray-200 bg-white py-1 shadow-pop">
      <p class="px-3 py-1.5 text-[11px] font-semibold uppercase tracking-wide text-gray-400">
        选择智能体
      </p>
      <button
        v-for="(a, i) in mentionAgents"
        :key="a.id"
        @click="pickMention(a)"
        @mouseenter="mentionIndex = i"
        class="flex w-full items-center gap-2.5 px-3 py-2 text-left transition-colors"
        :class="i === mentionIndex ? 'bg-primary-50' : 'hover:bg-gray-50'"
      >
        <span
          class="flex h-6 w-6 shrink-0 items-center justify-center rounded-md text-white"
          :style="{ backgroundColor: a.color || '#2563eb' }"
        >
          <Cloud class="h-3.5 w-3.5" :stroke-width="2.2" />
        </span>
        <div class="min-w-0 flex-1">
          <p class="truncate text-[13px] font-medium text-gray-700">{{ a.name }}</p>
          <p v-if="a.description" class="truncate text-[11px] text-gray-400">{{ a.description }}</p>
        </div>
        <span class="rounded bg-gray-100 px-1.5 py-0.5 text-[10px] text-gray-500">
          {{ a.is_system ? '系统' : a.agent_type || 'dify' }}
        </span>
      </button>
      <p v-if="!mentionAgents.length" class="px-3 py-2 text-[12px] text-gray-400">
        未找到匹配的智能体
      </p>
    </div>

    <!-- Model selector dropdown -->
    <div v-if="modelDropdown" class="fixed inset-0 z-10" @click="modelDropdown = false" />
    <div
      v-if="modelDropdown"
      class="absolute bottom-full right-0 z-20 mb-2 max-h-[420px] w-64 overflow-y-auto overflow-x-hidden rounded-xl border border-gray-200 bg-white py-1 shadow-pop"
    >
      <p class="px-3 py-1.5 text-[11px] font-semibold uppercase tracking-wide text-gray-400">
        选择模型
      </p>
      <div v-for="[providerName, list] in groupedModels" :key="providerName">
        <p class="px-3 py-1 text-[11px] font-medium text-gray-400">{{ providerName }}</p>
        <button
          v-for="m in list"
          :key="m.id"
          @click="pickModel(m.id)"
          class="flex w-full items-center justify-between px-3 py-2 text-left text-sm transition-colors hover:bg-gray-50"
          :class="store.selectedModel === m.id ? 'text-primary-600' : 'text-gray-700'"
        >
          <span class="flex min-w-0 flex-1 items-center gap-2">
            <span class="truncate font-medium">{{ m.name }}</span>
            <Star
              v-if="store.defaultModelRef === m.id"
              class="h-3 w-3 shrink-0 text-amber-400"
            />
          </span>
          <Check v-if="store.selectedModel === m.id" class="ml-2 h-4 w-4 shrink-0" />
        </button>
      </div>
    </div>

    <!-- Agent selector dropdown -->
    <div v-if="agentDropdown" class="fixed inset-0 z-10" @click="agentDropdown = false" />
    <div
      v-if="agentDropdown"
      class="absolute bottom-full left-0 z-20 mb-2 w-72 overflow-hidden rounded-xl border border-gray-200 bg-white py-1 shadow-pop"
    >
      <p class="px-3 py-1.5 text-[11px] font-semibold uppercase tracking-wide text-gray-400">
        选择智能体
      </p>
      <button
        v-for="a in allAgents"
        :key="a.id"
        @click="pickAgent(a)"
        class="flex w-full items-center gap-2.5 px-3 py-2 text-left transition-colors hover:bg-gray-50"
        :class="agent.id === a.id ? 'bg-primary-50' : ''"
      >
        <span
          class="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg text-white"
          :style="{ backgroundColor: a.color || '#2563eb' }"
        >
          <Cloud class="h-4 w-4" :stroke-width="2.2" />
        </span>
        <div class="min-w-0 flex-1">
          <p class="truncate text-[13px] font-medium text-gray-700">
            {{ a.name }}
            <span v-if="a.is_system" class="ml-1 text-[10px] text-primary-500">系统</span>
          </p>
          <p v-if="a.description" class="truncate text-[11px] text-gray-400">{{ a.description }}</p>
        </div>
        <Check v-if="agent.id === a.id" class="h-4 w-4 text-primary-600" />
      </button>
    </div>

    <!-- Input container -->
    <div
      class="rounded-2xl border border-gray-200 bg-white p-2 shadow-card transition-colors focus-within:border-primary-400 focus-within:ring-2 focus-within:ring-primary-100"
      :class="disabled && 'opacity-60'"
    >
      <!-- Textarea -->
      <textarea
        ref="textareaRef"
        v-model="text"
        :disabled="disabled"
        rows="1"
        placeholder="说点什么吧，比如查询天气信息；也可通过 @ 快速调用已创建智能体进行对话"
        class="scrollbar-thin max-h-[120px] w-full resize-none border-0 bg-transparent px-2 py-2 text-[14px] leading-6 text-gray-800 outline-none placeholder:text-gray-400"
        @input="handleInput"
        @keydown="onKeyDown"
        @blur="setTimeout(() => (showMention = false), 150)"
      />

      <!-- Bottom row -->
      <div class="mt-1 flex items-center justify-between gap-2">
        <!-- Agent selector pill -->
        <button
          @click="agentDropdown = !agentDropdown"
          class="flex shrink-0 items-center gap-1.5 rounded-full border border-gray-200 bg-gray-50 py-1 pl-1 pr-2 text-[13px] font-medium text-gray-600 transition-colors hover:bg-gray-100"
          title="切换智能体"
        >
          <span
            class="flex h-5 w-5 items-center justify-center rounded-full text-white"
            :style="{ backgroundColor: agent.color || '#2563eb' }"
          >
            <Cloud class="h-3 w-3" :stroke-width="2.4" />
          </span>
          <span class="max-w-[110px] truncate">{{ agent.name }}</span>
          <ChevronDown class="h-3.5 w-3.5 text-gray-400" />
        </button>

        <!-- Right cluster: model label + send -->
        <div class="flex items-center gap-2">
          <button
            @click="modelDropdown = !modelDropdown"
            class="flex shrink-0 items-center gap-1 rounded-full px-2 py-1 text-[12px] text-gray-500 transition-colors hover:bg-gray-100"
            title="选择模型"
          >
            <span class="text-gray-400">LLM:</span>
            <span class="max-w-[120px] truncate font-medium text-gray-600">{{ selectedModelName }}</span>
            <ChevronDown class="h-3 w-3 text-gray-400" />
          </button>

          <!-- Send / Stop button -->
          <button
            @click="submit"
            :disabled="!loading && !hasText"
            class="flex h-8 w-8 shrink-0 items-center justify-center rounded-full transition-all"
            :class="
              loading
                ? 'bg-gray-800 text-white hover:bg-gray-900 active:scale-95'
                : canSend
                  ? 'bg-primary-600 text-white hover:bg-primary-700 active:scale-95'
                  : 'cursor-not-allowed bg-gray-100 text-gray-300'
            "
            :title="loading ? '停止生成' : '发送'"
          >
            <Square v-if="loading" class="h-3 w-3" :stroke-width="3" />
            <Send v-else class="h-4 w-4" :stroke-width="2" />
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
