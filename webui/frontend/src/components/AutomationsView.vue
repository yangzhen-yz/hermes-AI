<script setup>
import { ref, onMounted, computed } from 'vue'
import {
  Clock,
  Plus,
  Search,
  Trash2,
  Power,
  PowerOff,
  MessageSquarePlus,
  Calendar,
  History,
  LayoutTemplate,
  X,
  Cpu,
} from 'lucide-vue-next'
import * as api from '../api'
import { showError } from '../store'

const jobs = ref([])
const loading = ref(false)
const showCreate = ref(false)
const search = ref('')
const activeTab = ref('configured') // configured | history | templates

const form = ref({
  name: '',
  prompt: '',
  schedule_expr: '0 9 * * *',
  model: '',
  enabled: true,
})

const filteredJobs = computed(() => {
  const kw = search.value.trim().toLowerCase()
  if (!kw) return jobs.value
  return jobs.value.filter(
    (j) => (j.name || '').toLowerCase().includes(kw) || (j.prompt || '').toLowerCase().includes(kw),
  )
})

const executionHistory = computed(() => {
  return jobs.value
    .filter((j) => j.last_run_at)
    .slice()
    .sort((a, b) => new Date(b.last_run_at) - new Date(a.last_run_at))
})

async function loadJobs() {
  loading.value = true
  try {
    const r = await api.getAutomations()
    jobs.value = r.jobs || []
  } catch (e) {
    showError('加载自动化任务失败: ' + e.message)
  } finally {
    loading.value = false
  }
}

function resetForm() {
  form.value = { name: '', prompt: '', schedule_expr: '0 9 * * *', model: '', enabled: true }
}

async function handleCreate() {
  if (!form.value.name.trim() || !form.value.prompt.trim()) {
    showError('请填写任务名称和任务内容')
    return
  }
  try {
    await api.createAutomation({
      name: form.value.name.trim(),
      prompt: form.value.prompt.trim(),
      schedule_expr: form.value.schedule_expr.trim(),
      model: form.value.model.trim() || null,
      enabled: form.value.enabled,
    })
    showCreate.value = false
    resetForm()
    await loadJobs()
  } catch (e) {
    showError('创建失败: ' + e.message)
  }
}

async function handleToggle(job) {
  // Optimistic update: flip local state immediately so the button doesn't flicker.
  const original = job.enabled
  job.enabled = !original
  try {
    // Backend returns the updated job; patch only this element instead of
    // reloading the whole list (reloading would re-render every card and flicker).
    const updated = await api.toggleAutomation(job.id)
    const idx = jobs.value.findIndex((j) => j.id === job.id)
    if (idx !== -1) jobs.value[idx] = updated
  } catch (e) {
    job.enabled = original
    showError('操作失败: ' + e.message)
  }
}

async function handleDelete(job) {
  if (!confirm(`确定删除任务 "${job.name}" ？`)) return
  try {
    await api.deleteAutomation(job.id)
    await loadJobs()
  } catch (e) {
    showError('删除失败: ' + e.message)
  }
}

/** Open a chat with a pre-filled prompt to create the task conversationally. */
function createViaChat() {
  // Emit to parent through a custom event on window for simplicity,
  // or use the store pendingPrompt mechanism.
  window.dispatchEvent(
    new CustomEvent('open-chat-with-prompt', {
      detail: '帮我创建一个定时任务：请描述任务名称、触发时间（cron 或自然语言）和要执行的内容。',
    }),
  )
}

const templates = [
  { label: '每日早报', expr: '0 9 * * *', prompt: '生成今日科技早报并推送到聊天' },
  { label: '工作日股票筛选', expr: '0 20 * * 1-5', prompt: '筛选今日股票并输出报告' },
  { label: '每周总结', expr: '0 18 * * 5', prompt: '生成本周工作学习总结' },
]

function useTemplate(t) {
  form.value.name = t.label
  form.value.schedule_expr = t.expr
  form.value.prompt = t.prompt
}

function useTemplateAndOpen(t) {
  useTemplate(t)
  showCreate.value = true
}

onMounted(loadJobs)
</script>

<template>
  <div class="flex h-full flex-col bg-canvas">
    <!-- Header -->
    <div class="flex h-14 shrink-0 items-center justify-between border-b border-gray-200 bg-white px-6">
      <div class="flex items-center gap-2">
        <Clock class="h-5 w-5 text-primary-600" />
        <h1 class="text-base font-semibold text-gray-800">自动化</h1>
      </div>
      <div class="flex items-center gap-2">
        <button
          @click="createViaChat"
          class="flex items-center gap-1.5 rounded-lg border border-gray-200 bg-white px-3 py-1.5 text-sm font-medium text-gray-600 transition-colors hover:bg-gray-50"
        >
          <MessageSquarePlus class="h-4 w-4" />
          在对话中创建
        </button>
        <button
          @click="showCreate = true"
          class="flex items-center gap-1.5 rounded-lg bg-primary-600 px-3 py-1.5 text-sm font-medium text-white shadow-sm transition-colors hover:bg-primary-700"
        >
          <Plus class="h-4 w-4" />
          新建任务
        </button>
      </div>
    </div>

    <!-- Sub-tabs -->
    <div class="flex shrink-0 items-center gap-1 border-b border-gray-200 bg-white px-6">
      <button
        @click="activeTab = 'configured'"
        class="relative px-3 py-2.5 text-sm font-medium transition-colors"
        :class="activeTab === 'configured' ? 'text-primary-600' : 'text-gray-500 hover:text-gray-800'"
      >
        已配置
        <span v-if="activeTab === 'configured'" class="absolute -bottom-[1px] left-0 right-0 h-[2px] rounded-full bg-primary-600" />
      </button>
      <button
        @click="activeTab = 'history'"
        class="relative px-3 py-2.5 text-sm font-medium transition-colors"
        :class="activeTab === 'history' ? 'text-primary-600' : 'text-gray-500 hover:text-gray-800'"
      >
        执行历史
        <span v-if="activeTab === 'history'" class="absolute -bottom-[1px] left-0 right-0 h-[2px] rounded-full bg-primary-600" />
      </button>
      <button
        @click="activeTab = 'templates'"
        class="relative px-3 py-2.5 text-sm font-medium transition-colors"
        :class="activeTab === 'templates' ? 'text-primary-600' : 'text-gray-500 hover:text-gray-800'"
      >
        任务模板
        <span v-if="activeTab === 'templates'" class="absolute -bottom-[1px] left-0 right-0 h-[2px] rounded-full bg-primary-600" />
      </button>
      <div class="ml-auto w-64">
        <div class="relative">
          <Search class="absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-gray-400" />
          <input
            v-model="search"
            type="text"
            placeholder="搜索任务"
            class="w-full rounded-lg border border-gray-200 bg-white py-1.5 pl-8 pr-2.5 text-[13px] outline-none focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
          />
        </div>
      </div>
    </div>

    <!-- Content -->
    <div class="flex-1 overflow-y-auto p-6">
      <div v-if="loading" class="py-16 text-center text-sm text-gray-400">加载中…</div>

      <!-- Configured jobs -->
      <template v-else-if="activeTab === 'configured'">
        <div v-if="filteredJobs.length === 0" class="py-16 text-center">
          <Clock class="mx-auto mb-3 h-10 w-10 text-gray-300" />
          <p class="text-sm text-gray-400">暂无自动化任务</p>
          <p class="mt-1 text-xs text-gray-300">点击右上角"新建任务"或"在对话中创建"</p>
        </div>
        <div v-else class="space-y-3">
          <div
            v-for="job in filteredJobs"
            :key="job.id"
            class="rounded-xl border border-gray-200 bg-white p-4 transition-shadow hover:shadow-md"
          >
            <div class="flex items-start justify-between">
              <div class="min-w-0 flex-1">
                <div class="flex items-center gap-2">
                  <h3 class="truncate text-sm font-semibold text-gray-800">{{ job.name }}</h3>
                  <span
                    class="shrink-0 rounded-full px-2 py-0.5 text-[11px]"
                    :class="job.enabled ? 'bg-green-50 text-green-600' : 'bg-gray-100 text-gray-400'"
                  >{{ job.enabled ? '已启用' : '已暂停' }}</span>
                </div>
                <p class="mt-1 line-clamp-2 text-xs text-gray-500">{{ job.prompt }}</p>
                <div class="mt-2 flex flex-wrap items-center gap-3 text-[11px] text-gray-400">
                  <span class="flex items-center gap-1">
                    <Calendar class="h-3.5 w-3.5" />
                    {{ job.schedule_display || job.schedule?.expr }}
                  </span>
                  <span v-if="job.model" class="flex items-center gap-1">
                    <Cpu class="h-3.5 w-3.5" />
                    {{ job.model }}
                  </span>
                  <span v-if="job.next_run_at">下次: {{ job.next_run_at.slice(0, 16).replace('T', ' ') }}</span>
                  <span v-if="job.last_run_at">上次: {{ job.last_run_at.slice(0, 16).replace('T', ' ') }}</span>
                  <span
                    v-if="job.last_status"
                    :class="job.last_status === 'success' ? 'text-green-500' : 'text-red-400'"
                  >状态: {{ job.last_status }}</span>
                </div>
              </div>
              <div class="flex shrink-0 items-center gap-1">
                <button
                  @click="handleToggle(job)"
                  class="rounded p-1.5 text-gray-400 transition-colors hover:bg-gray-100"
                  :title="job.enabled ? '暂停' : '启用'"
                >
                  <Power v-if="job.enabled" class="h-4 w-4" />
                  <PowerOff v-else class="h-4 w-4" />
                </button>
                <button
                  @click="handleDelete(job)"
                  class="rounded p-1.5 text-gray-400 transition-colors hover:bg-red-50 hover:text-red-500"
                  title="删除"
                >
                  <Trash2 class="h-4 w-4" />
                </button>
              </div>
            </div>
          </div>
        </div>
      </template>

      <!-- Execution history -->
      <template v-else-if="activeTab === 'history'">
        <div v-if="executionHistory.length === 0" class="py-16 text-center">
          <History class="mx-auto mb-3 h-10 w-10 text-gray-300" />
          <p class="text-sm text-gray-400">暂无执行记录</p>
          <p class="mt-1 text-xs text-gray-300">已配置的任务运行后，执行结果会出现在这里</p>
        </div>
        <div v-else class="space-y-3">
          <div
            v-for="job in executionHistory"
            :key="job.id"
            class="rounded-xl border border-gray-200 bg-white p-4 transition-shadow hover:shadow-md"
          >
            <div class="flex items-start justify-between">
              <div class="min-w-0 flex-1">
                <div class="flex items-center gap-2">
                  <h3 class="truncate text-sm font-semibold text-gray-800">{{ job.name }}</h3>
                  <span
                    class="shrink-0 rounded-full px-2 py-0.5 text-[11px]"
                    :class="job.last_status === 'success' ? 'bg-green-50 text-green-600' : 'bg-red-50 text-red-500'"
                  >{{ job.last_status === 'success' ? '成功' : (job.last_status || '未知') }}</span>
                </div>
                <p class="mt-1 line-clamp-2 text-xs text-gray-500">{{ job.prompt }}</p>
                <div class="mt-2 flex flex-wrap items-center gap-3 text-[11px] text-gray-400">
                  <span class="flex items-center gap-1">
                    <History class="h-3.5 w-3.5" />
                    执行时间: {{ job.last_run_at.slice(0, 16).replace('T', ' ') }}
                  </span>
                  <span v-if="job.last_error" class="text-red-400">错误: {{ job.last_error }}</span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </template>

      <!-- Task templates -->
      <template v-else-if="activeTab === 'templates'">
        <div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <div
            v-for="t in templates"
            :key="t.label"
            class="rounded-xl border border-gray-200 bg-white p-4 transition-shadow hover:shadow-md"
          >
            <div class="mb-3 flex h-10 w-10 items-center justify-center rounded-lg bg-primary-50 text-primary-600">
              <LayoutTemplate class="h-5 w-5" />
            </div>
            <h3 class="text-sm font-semibold text-gray-800">{{ t.label }}</h3>
            <p class="mt-1 text-xs text-gray-500">{{ t.prompt }}</p>
            <p class="mt-2 text-[11px] font-mono text-gray-400">{{ t.expr }}</p>
            <button
              @click="useTemplateAndOpen(t)"
              class="mt-4 w-full rounded-lg border border-gray-200 py-1.5 text-xs font-medium text-gray-600 transition-colors hover:border-primary-300 hover:bg-primary-50"
            >
              使用模板
            </button>
          </div>
        </div>
      </template>
    </div>

    <!-- Create modal -->
    <Transition name="fade">
      <div
        v-if="showCreate"
        class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
        @click.self="showCreate = false"
      >
        <div class="flex max-h-[90vh] w-full max-w-lg flex-col rounded-2xl bg-white shadow-xl">
          <div class="flex items-center justify-between border-b border-gray-100 px-6 py-4">
            <h2 class="text-base font-semibold text-gray-800">新建自动化任务</h2>
            <button @click="showCreate = false" class="rounded p-1 text-gray-400 hover:bg-gray-100">
              <X class="h-5 w-5" />
            </button>
          </div>

          <div class="flex-1 space-y-4 overflow-y-auto px-6 py-4">
            <!-- Templates -->
            <div>
              <p class="mb-2 flex items-center gap-1 text-xs font-medium text-gray-500">
                <LayoutTemplate class="h-3.5 w-3.5" /> 快速模板
              </p>
              <div class="flex flex-wrap gap-2">
                <button
                  v-for="t in templates"
                  :key="t.label"
                  @click="useTemplate(t)"
                  class="rounded-lg border border-gray-200 px-2.5 py-1 text-xs text-gray-600 transition-colors hover:border-primary-300 hover:bg-primary-50"
                >{{ t.label }}</button>
              </div>
            </div>

            <div>
              <label class="mb-1.5 block text-xs font-medium text-gray-500">任务名称</label>
              <input
                v-model="form.name"
                type="text"
                placeholder="例如：每日早报推送"
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm outline-none focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
              />
            </div>

            <div>
              <label class="mb-1.5 block text-xs font-medium text-gray-500">触发时间（cron 表达式）</label>
              <input
                v-model="form.schedule_expr"
                type="text"
                placeholder="0 9 * * *"
                class="w-full rounded-lg border border-gray-200 px-3 py-2 font-mono text-sm outline-none focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
              />
              <p class="mt-1 text-[11px] text-gray-400">格式：分 时 日 月 周，如 0 9 * * 1-5 表示工作日 9:00</p>
            </div>

            <div>
              <label class="mb-1.5 block text-xs font-medium text-gray-500">任务内容（发给模型的提示词）</label>
              <textarea
                v-model="form.prompt"
                rows="4"
                placeholder="描述该任务要执行的操作…"
                class="w-full resize-none rounded-lg border border-gray-200 px-3 py-2 text-sm outline-none focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
              />
            </div>

            <div>
              <label class="mb-1.5 block text-xs font-medium text-gray-500">模型（可选，留空用默认）</label>
              <input
                v-model="form.model"
                type="text"
                placeholder="qwen3.6-27b"
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm outline-none focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
              />
            </div>

            <label class="flex items-center gap-2 text-sm text-gray-600">
              <input type="checkbox" v-model="form.enabled" class="rounded border-gray-300" />
              创建后立即启用
            </label>
          </div>

          <div class="flex justify-end gap-2 border-t border-gray-100 px-6 py-4">
            <button
              @click="showCreate = false"
              class="rounded-lg px-4 py-2 text-sm font-medium text-gray-600 hover:bg-gray-100"
            >取消</button>
            <button
              @click="handleCreate"
              class="rounded-lg bg-primary-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-primary-700"
            >创建任务</button>
          </div>
        </div>
      </div>
    </Transition>
  </div>
</template>
