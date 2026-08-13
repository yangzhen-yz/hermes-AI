<script setup>
import { ref, computed, onMounted } from 'vue'
import {
  Cpu,
  Plus,
  RefreshCw,
  Pencil,
  Trash2,
  Star,
  Check,
  X,
  AlertCircle,
  Loader2,
  ExternalLink,
  ChevronDown,
  ChevronUp,
} from 'lucide-vue-next'
import { store, showError, loadModels, selectModel } from '../store'
import {
  getModelProviders,
  createModelProvider,
  updateModelProvider,
  deleteModelProvider,
  refreshProviderModels,
  setDefaultModel,
} from '../api'

const loading = ref(false)
const error = ref('')
const expanded = ref(new Set())

const showAdd = ref(false)
const editingProvider = ref(null)

const form = ref({
  id: '',
  name: '',
  api_base: '',
  api_key: '',
  provider_type: 'openai',
  is_enabled: true,
})

const groupedModels = computed(() => {
  const map = {}
  for (const p of store.modelProviders) {
    map[p.id] = { provider: p, models: [] }
  }
  for (const m of store.models) {
    if (map[m.provider_id]) {
      map[m.provider_id].models.push(m)
    }
  }
  return Object.values(map)
})

function isExpanded(providerId) {
  return expanded.value.has(providerId)
}

function toggleExpand(providerId) {
  if (expanded.value.has(providerId)) {
    expanded.value.delete(providerId)
  } else {
    expanded.value.add(providerId)
  }
}

function resetForm() {
  form.value = {
    id: '',
    name: '',
    api_base: '',
    api_key: '',
    provider_type: 'openai',
    is_enabled: true,
  }
}

function startAdd() {
  resetForm()
  editingProvider.value = null
  showAdd.value = true
}

function startEdit(provider) {
  editingProvider.value = provider
  form.value = {
    id: provider.id,
    name: provider.name,
    api_base: provider.api_base,
    api_key: provider.api_key || '',
    provider_type: provider.provider_type,
    is_enabled: provider.is_enabled,
  }
  showAdd.value = true
}

function closeForm() {
  showAdd.value = false
  editingProvider.value = null
  resetForm()
}

async function handleSave() {
  if (!form.value.id.trim() || !form.value.name.trim() || !form.value.api_base.trim()) {
    error.value = '请填写完整信息'
    return
  }
  loading.value = true
  error.value = ''
  try {
    const payload = {
      id: form.value.id.trim(),
      name: form.value.name.trim(),
      api_base: form.value.api_base.trim(),
      api_key: form.value.api_key.trim() || undefined,
      provider_type: form.value.provider_type,
      is_enabled: form.value.is_enabled,
    }
    if (editingProvider.value) {
      await updateModelProvider(editingProvider.value.id, payload)
    } else {
      await createModelProvider(payload)
    }
    await loadModels()
    closeForm()
  } catch (e) {
    error.value = e.message || '保存失败'
  } finally {
    loading.value = false
  }
}

async function handleDelete(provider) {
  if (!confirm(`确定删除 provider「${provider.name}」吗？`)) return
  loading.value = true
  try {
    await deleteModelProvider(provider.id)
    await loadModels()
  } catch (e) {
    showError(e.message || '删除失败')
  } finally {
    loading.value = false
  }
}

async function handleRefresh(provider) {
  loading.value = true
  try {
    await refreshProviderModels(provider.id)
    await loadModels()
  } catch (e) {
    showError(e.message || '刷新模型失败')
  } finally {
    loading.value = false
  }
}

async function handleSetDefault(model) {
  loading.value = true
  try {
    await setDefaultModel(model.id)
    store.defaultModelRef = model.id
    // Also switch the current chat model to the new default.
    selectModel(model.id)
    await loadModels()
  } catch (e) {
    showError(e.message || '设置默认模型失败')
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  if (!store.models.length && !store.modelsLoading) {
    loadModels()
  }
})
</script>

<template>
  <main class="flex min-w-0 flex-1 flex-col bg-canvas">
    <!-- Header -->
    <div class="flex h-14 shrink-0 items-center justify-between border-b border-gray-200 bg-white px-5">
      <div class="flex items-center gap-2">
        <Cpu class="h-5 w-5 text-primary-600" :stroke-width="2.2" />
        <h1 class="text-base font-semibold text-gray-800">模型管理</h1>
      </div>
      <button
        @click="startAdd"
        class="flex items-center gap-1.5 rounded-lg bg-primary-600 px-3 py-1.5 text-sm font-medium text-white shadow-sm transition-colors hover:bg-primary-700"
      >
        <Plus class="h-4 w-4" />
        新增服务
      </button>
    </div>

    <!-- Content -->
    <div class="scrollbar-thin flex-1 overflow-y-auto p-5">
      <!-- Loading -->
      <div v-if="store.modelsLoading && !groupedModels.length" class="flex flex-col items-center justify-center py-20">
        <Loader2 class="h-8 w-8 animate-spin text-primary-500" />
        <p class="mt-3 text-sm text-gray-500">加载模型服务...</p>
      </div>

      <!-- Empty -->
      <div
        v-else-if="!groupedModels.length"
        class="flex flex-col items-center justify-center rounded-2xl border border-dashed border-gray-300 bg-white py-16"
      >
        <Cpu class="mb-3 h-10 w-10 text-gray-300" />
        <p class="text-sm text-gray-500">暂无模型服务</p>
        <button
          @click="startAdd"
          class="mt-3 text-sm font-medium text-primary-600 hover:text-primary-700"
        >
          添加第一个服务
        </button>
      </div>

      <!-- Provider list -->
      <div v-else class="mx-auto max-w-3xl space-y-4">
        <div
          v-for="{ provider, models } in groupedModels"
          :key="provider.id"
          class="overflow-hidden rounded-xl border border-gray-200 bg-white shadow-sm"
        >
          <!-- Provider header -->
          <div class="flex items-center justify-between px-4 py-3">
            <div class="flex min-w-0 items-center gap-3">
              <div
                class="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-white"
                :class="provider.is_builtin ? 'bg-primary-500' : 'bg-indigo-500'"
              >
                <Cpu class="h-4.5 w-4.5" :stroke-width="2.2" />
              </div>
              <div class="min-w-0">
                <div class="flex items-center gap-2">
                  <h3 class="truncate text-sm font-semibold text-gray-800">{{ provider.name }}</h3>
                  <span
                    v-if="provider.is_builtin"
                    class="shrink-0 rounded bg-primary-50 px-1.5 py-0.5 text-[10px] font-medium text-primary-600"
                  >
                    内置
                  </span>
                  <span
                    v-if="!provider.is_enabled"
                    class="shrink-0 rounded bg-gray-100 px-1.5 py-0.5 text-[10px] font-medium text-gray-500"
                  >
                    已禁用
                  </span>
                </div>
                <div class="mt-0.5 flex items-center gap-2 text-[12px] text-gray-500">
                  <span class="rounded bg-gray-100 px-1.5 py-0.5">{{ provider.provider_type }}</span>
                  <span class="truncate">{{ provider.api_base }}</span>
                </div>
              </div>
            </div>

            <div class="flex shrink-0 items-center gap-1">
              <button
                @click="handleRefresh(provider)"
                class="rounded p-1.5 text-gray-400 transition-colors hover:bg-gray-100 hover:text-primary-600"
                title="刷新模型列表"
              >
                <RefreshCw class="h-4 w-4" />
              </button>
              <button
                v-if="!provider.is_builtin"
                @click="startEdit(provider)"
                class="rounded p-1.5 text-gray-400 transition-colors hover:bg-gray-100 hover:text-gray-600"
                title="编辑"
              >
                <Pencil class="h-4 w-4" />
              </button>
              <button
                v-if="!provider.is_builtin"
                @click="handleDelete(provider)"
                class="rounded p-1.5 text-gray-400 transition-colors hover:bg-gray-100 hover:text-red-500"
                title="删除"
              >
                <Trash2 class="h-4 w-4" />
              </button>
              <button
                @click="toggleExpand(provider.id)"
                class="rounded p-1.5 text-gray-400 transition-colors hover:bg-gray-100"
              >
                <ChevronUp v-if="isExpanded(provider.id)" class="h-4 w-4" />
                <ChevronDown v-else class="h-4 w-4" />
              </button>
            </div>
          </div>

          <!-- Models list -->
          <div v-if="isExpanded(provider.id)" class="border-t border-gray-100 bg-gray-50/50 px-4 py-3">
            <div v-if="!models.length" class="py-4 text-center text-sm text-gray-400">
              暂无模型，点击刷新按钮拉取
            </div>
            <div v-else class="grid gap-2 sm:grid-cols-2">
              <div
                v-for="m in models"
                :key="m.id"
                class="flex items-center justify-between rounded-lg border border-gray-200 bg-white px-3 py-2"
                :class="store.defaultModelRef === m.id ? 'ring-1 ring-primary-200' : ''"
              >
                <div class="min-w-0">
                  <p class="truncate text-[13px] font-medium text-gray-700">{{ m.name }}</p>
                  <p class="truncate text-[11px] text-gray-400">{{ m.model_id }}</p>
                </div>
                <button
                  v-if="store.defaultModelRef !== m.id"
                  @click="handleSetDefault(m)"
                  class="ml-2 shrink-0 rounded-md p-1.5 text-gray-400 transition-colors hover:bg-primary-50 hover:text-primary-600"
                  title="设为默认"
                >
                  <Star class="h-3.5 w-3.5" />
                </button>
                <span
                  v-else
                  class="ml-2 flex shrink-0 items-center gap-1 rounded bg-primary-50 px-2 py-1 text-[11px] font-medium text-primary-600"
                >
                  <Check class="h-3 w-3" />
                  默认
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- Add/Edit modal -->
    <Transition name="fade">
      <div
        v-if="showAdd"
        class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
        @click.self="closeForm"
      >
        <div class="w-full max-w-md rounded-2xl bg-white p-5 shadow-xl">
          <div class="mb-4 flex items-center justify-between">
            <h2 class="text-base font-semibold text-gray-800">
              {{ editingProvider ? '编辑服务' : '新增服务' }}
            </h2>
            <button @click="closeForm" class="rounded p-1 text-gray-400 hover:bg-gray-100">
              <X class="h-4 w-4" />
            </button>
          </div>

          <div v-if="error" class="mb-4 flex items-center gap-2 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600">
            <AlertCircle class="h-4 w-4" />
            <span>{{ error }}</span>
          </div>

          <div class="space-y-3">
            <div>
              <label class="mb-1 block text-[12px] font-medium text-gray-600">标识 ID</label>
              <input
                v-model="form.id"
                :disabled="!!editingProvider"
                placeholder="如 deepseek"
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm text-gray-800 outline-none transition-colors placeholder:text-gray-400 focus:border-primary-400 focus:ring-2 focus:ring-primary-100 disabled:bg-gray-50"
              />
            </div>
            <div>
              <label class="mb-1 block text-[12px] font-medium text-gray-600">显示名称</label>
              <input
                v-model="form.name"
                placeholder="如 DeepSeek"
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm text-gray-800 outline-none transition-colors placeholder:text-gray-400 focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
              />
            </div>
            <div>
              <label class="mb-1 block text-[12px] font-medium text-gray-600">API Base</label>
              <input
                v-model="form.api_base"
                placeholder="https://api.deepseek.com/v1"
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm text-gray-800 outline-none transition-colors placeholder:text-gray-400 focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
              />
            </div>
            <div>
              <label class="mb-1 block text-[12px] font-medium text-gray-600">API Key</label>
              <input
                v-model="form.api_key"
                type="password"
                placeholder="sk-..."
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm text-gray-800 outline-none transition-colors placeholder:text-gray-400 focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
              />
            </div>
            <div>
              <label class="mb-1 block text-[12px] font-medium text-gray-600">类型</label>
              <select
                v-model="form.provider_type"
                class="w-full rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm text-gray-800 outline-none focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
              >
                <option value="openai">OpenAI 兼容</option>
                <option value="hermes">Hermes Agent</option>
              </select>
            </div>
            <label class="flex items-center gap-2 text-sm text-gray-700">
              <input v-model="form.is_enabled" type="checkbox" class="h-4 w-4 rounded border-gray-300 text-primary-600" />
              启用
            </label>
          </div>

          <div class="mt-5 flex justify-end gap-2">
            <button
              @click="closeForm"
              class="rounded-lg border border-gray-200 px-4 py-2 text-sm font-medium text-gray-600 transition-colors hover:bg-gray-50"
            >
              取消
            </button>
            <button
              @click="handleSave"
              :disabled="loading"
              class="flex items-center gap-1.5 rounded-lg bg-primary-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-primary-700 disabled:opacity-60"
            >
              <Loader2 v-if="loading" class="h-4 w-4 animate-spin" />
              <Check v-else class="h-4 w-4" />
              {{ editingProvider ? '保存' : '添加' }}
            </button>
          </div>
        </div>
      </div>
    </Transition>
  </main>
</template>

<style scoped>
.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.2s ease;
}
.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}
</style>
