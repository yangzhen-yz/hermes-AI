<script setup>
import { computed } from 'vue'
import {
  Cloud,
  Bot,
  Brain,
  Plus,
  Trash2,
  X,
  Sparkles,
} from 'lucide-vue-next'
import {
  store,
  allAgents,
  selectAgent,
  removeAgent,
  toggleAgentPanel,
  currentAgentResolved,
} from '../store'

const emit = defineEmits(['add-agent', 'select-agent'])

const agents = computed(() => allAgents.value)
const activeAgent = computed(() => currentAgentResolved.value)

function iconFor(agent) {
  if (agent.icon === 'brain') return Brain
  if (agent.icon === 'sparkles') return Sparkles
  return agent.is_system ? Brain : Bot
}

async function handleDelete(id, name) {
  if (!confirm(`确定要删除智能体「${name}」吗？此操作不可撤销。`)) return
  await removeAgent(id)
}

function handlePick(agent) {
  selectAgent(agent)
  emit('select-agent', agent)
}
</script>

<template>
  <aside
    class="flex h-full w-[280px] shrink-0 flex-col border-l border-gray-200 bg-white"
  >
    <!-- Header -->
    <div class="flex h-12 shrink-0 items-center justify-between border-b border-gray-200 px-4">
      <div class="flex items-center gap-2">
        <Cloud class="h-4 w-4 text-primary-600" />
        <span class="text-sm font-semibold text-gray-800">智能体</span>
        <span class="rounded-full bg-gray-100 px-1.5 py-0.5 text-[11px] text-gray-400">
          {{ agents.length }}
        </span>
      </div>
      <button
        @click="toggleAgentPanel(false)"
        class="rounded-md p-1 text-gray-400 transition-colors hover:bg-gray-100 hover:text-gray-600"
        title="关闭"
      >
        <X class="h-4 w-4" />
      </button>
    </div>

    <!-- Agent list -->
    <div class="scrollbar-thin flex-1 overflow-y-auto p-3">
      <p class="mb-2 px-1 text-[11px] font-semibold uppercase tracking-wide text-gray-400">
        全部智能体
      </p>

      <div v-if="store.agentsLoading" class="space-y-2">
        <div
          v-for="n in 3"
          :key="n"
          class="h-20 animate-pulse rounded-xl bg-gray-100"
        />
      </div>

      <div v-else class="space-y-2">
        <button
          v-for="agent in agents"
          :key="agent.id"
          @click="handlePick(agent)"
          class="group relative w-full overflow-hidden rounded-xl border p-3 text-left transition-all hover:shadow-sm"
          :class="
            activeAgent.id === agent.id
              ? 'border-primary-300 bg-primary-50/60 ring-1 ring-primary-200'
              : 'border-gray-200 bg-white hover:border-gray-300'
          "
        >
          <div class="flex items-start gap-2.5">
            <span
              class="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-white shadow-sm"
              :style="{ backgroundColor: agent.color || '#2563eb' }"
            >
              <component :is="iconFor(agent)" class="h-5 w-5" :stroke-width="2" />
            </span>
            <div class="min-w-0 flex-1">
              <div class="flex items-center gap-1.5">
                <p class="truncate text-[13px] font-semibold text-gray-800">{{ agent.name }}</p>
                <span
                  v-if="agent.is_system"
                  class="rounded bg-primary-100 px-1.5 py-0.5 text-[10px] font-medium text-primary-700"
                >
                  系统
                </span>
                <span
                  v-else
                  class="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-medium text-amber-700"
                >
                  {{ agent.agent_type || 'dify' }}
                </span>
              </div>
              <p class="mt-0.5 line-clamp-2 text-[12px] leading-4 text-gray-500">
                {{ agent.description || '暂无描述' }}
              </p>
            </div>
          </div>

          <!-- Delete (non-system only) -->
          <span
            v-if="!agent.is_system"
            @click.stop="handleDelete(agent.id, agent.name)"
            class="absolute right-2 top-2 hidden rounded p-1 text-gray-300 transition-colors hover:bg-red-50 hover:text-red-500 group-hover:block"
            title="删除"
          >
            <Trash2 class="h-3.5 w-3.5" />
          </span>

          <!-- Active check -->
          <span
            v-if="activeAgent.id === agent.id"
            class="absolute right-2 bottom-2 h-2 w-2 rounded-full bg-primary-600"
          />
        </button>
      </div>
    </div>

    <!-- Add agent button -->
    <div class="border-t border-gray-200 p-3">
      <button
        @click="emit('add-agent')"
        class="flex w-full items-center justify-center gap-1.5 rounded-lg border border-dashed border-primary-300 bg-primary-50/40 px-3 py-2.5 text-sm font-medium text-primary-600 transition-all hover:border-primary-400 hover:bg-primary-50"
      >
        <Plus class="h-4 w-4" :stroke-width="2.4" />
        <span>添加智能体</span>
      </button>
      <p class="mt-2 text-center text-[11px] text-gray-400">
        注册 Dify 智能体接入对话
      </p>
    </div>
  </aside>
</template>
