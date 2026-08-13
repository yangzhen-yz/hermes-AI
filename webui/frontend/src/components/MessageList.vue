<script setup>
import { computed, reactive } from 'vue'
import { Cloud, Copy, RefreshCw, Check } from 'lucide-vue-next'
import { renderMarkdown } from '../markdown'
import { getAgentById, SYSTEM_AGENT } from '../store'

const props = defineProps({
  messages: { type: Array, default: () => [] },
  streaming: { type: Boolean, default: false },
  streamingIndex: { type: Number, default: -1 },
  conversationAgentId: { type: [String, Number], default: null },
})

const emit = defineEmits(['regenerate'])

const copiedState = reactive({})

function agentFor(msg) {
  // Prefer per-message agent info (set from SSE agent_info), else conversation agent.
  if (msg.agent_name) {
    return { name: msg.agent_name, color: msg.agent_color || '#2563eb', type: msg.agent_type }
  }
  if (msg.agent_id) {
    const a = getAgentById(msg.agent_id)
    return { name: a.name, color: a.color, type: a.agent_type }
  }
  if (props.conversationAgentId) {
    const a = getAgentById(props.conversationAgentId)
    return { name: a.name, color: a.color, type: a.agent_type }
  }
  return { name: SYSTEM_AGENT.name, color: SYSTEM_AGENT.color, type: 'system' }
}

const rendered = computed(() =>
  props.messages.map((m, idx) => {
    const isStreaming = props.streaming && idx === props.streamingIndex
    const html = renderMarkdown(m.content || '')
    return { ...m, html, isStreaming }
  }),
)

async function copy(idx, text) {
  try {
    await navigator.clipboard.writeText(text)
    copiedState[idx] = true
    setTimeout(() => {
      copiedState[idx] = false
    }, 1500)
  } catch {
    /* noop */
  }
}
</script>

<template>
  <div class="mx-auto w-full max-w-3xl px-4 py-6">
    <div
      v-for="(msg, idx) in rendered"
      :key="idx"
      class="animate-fade-in mb-6 flex gap-3"
      :class="msg.role === 'user' ? 'flex-row-reverse' : 'flex-row'"
    >
      <!-- Avatar -->
      <div
        class="flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-xs font-semibold shadow-sm"
        :class="
          msg.role === 'user'
            ? 'bg-gradient-to-br from-primary-400 to-primary-600 text-white'
            : 'bg-white ring-1 ring-gray-200'
        "
        :style="msg.role !== 'user' ? { color: agentFor(msg).color } : null"
      >
        <Cloud v-if="msg.role !== 'user'" class="h-5 w-5" :stroke-width="1.8" />
        <span v-else>我</span>
      </div>

      <!-- Bubble -->
      <div
        class="flex max-w-[80%] flex-col"
        :class="msg.role === 'user' ? 'items-end' : 'items-start'"
      >
        <!-- Agent badge above assistant messages -->
        <div
          v-if="msg.role === 'assistant'"
          class="mb-1 flex items-center gap-1.5 px-1"
        >
          <span
            class="flex items-center gap-1.5 rounded-full bg-white px-2 py-0.5 text-[11px] font-medium text-gray-500 shadow-sm ring-1 ring-gray-100"
          >
            <span
              class="h-1.5 w-1.5 rounded-full"
              :style="{ backgroundColor: agentFor(msg).color }"
            />
            <Cloud class="h-3 w-3" :style="{ color: agentFor(msg).color }" :stroke-width="2.2" />
            {{ agentFor(msg).name }}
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
          <!-- Typing indicator while streaming with no content yet -->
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

        <!-- Action row for assistant -->
        <div
          v-if="msg.role === 'assistant' && !msg.isStreaming"
          class="mt-1.5 flex items-center gap-1 px-1"
        >
          <button
            @click="copy(idx, msg.content)"
            class="flex items-center gap-1 rounded-md px-1.5 py-1 text-[11px] text-gray-400 transition-colors hover:bg-gray-100 hover:text-gray-600"
            title="复制"
          >
            <Check v-if="copiedState[idx]" class="h-3 w-3 text-emerald-500" />
            <Copy v-else class="h-3 w-3" />
            <span>{{ copiedState[idx] ? '已复制' : '复制' }}</span>
          </button>
          <button
            v-if="idx === rendered.length - 1"
            @click="emit('regenerate')"
            class="flex items-center gap-1 rounded-md px-1.5 py-1 text-[11px] text-gray-400 transition-colors hover:bg-gray-100 hover:text-gray-600"
            title="重新生成"
          >
            <RefreshCw class="h-3 w-3" />
            <span>重新生成</span>
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
