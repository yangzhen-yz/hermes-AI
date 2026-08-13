<script setup>
import { ref, reactive, computed } from 'vue'
import { X, Cloud, Loader2, Bot, Sparkles, Brain } from 'lucide-vue-next'
import { addAgent, showError } from '../store'

const emit = defineEmits(['close', 'created'])

const submitting = ref(false)
const errorMsg = ref('')

const form = reactive({
  name: '',
  description: '',
  dify_api_key: '',
  dify_api_base: '',
  dify_user: '',
  icon: 'bot',
  color: '#2563eb',
})

const iconOptions = [
  { key: 'bot', label: '机器人', comp: Bot },
  { key: 'sparkles', label: '闪光', comp: Sparkles },
  { key: 'brain', label: '大脑', comp: Brain },
]

const colorOptions = [
  '#2563eb', '#7c3aed', '#db2777', '#dc2626',
  '#ea580c', '#ca8a04', '#16a34a', '#0891b2',
]

const canSubmit = computed(
  () => form.name.trim() && form.dify_api_key.trim() && !submitting.value,
)

async function handleSubmit() {
  if (!canSubmit.value) return
  errorMsg.value = ''
  submitting.value = true
  try {
    const payload = {
      name: form.name.trim(),
      description: form.description.trim(),
      dify_api_key: form.dify_api_key.trim(),
      icon: form.icon,
      color: form.color,
    }
    if (form.dify_api_base.trim()) payload.dify_api_base = form.dify_api_base.trim()
    if (form.dify_user.trim()) payload.dify_user = form.dify_user.trim()
    else payload.dify_user = 'hermes-admin'

    const agent = await addAgent(payload)
    emit('created', agent)
    emit('close')
  } catch (e) {
    errorMsg.value = e.message || '注册失败，请检查 API Key 与网络后重试'
  } finally {
    submitting.value = false
  }
}

function onBackdrop(e) {
  if (e.target === e.currentTarget) emit('close')
}
</script>

<template>
  <div
    class="fixed inset-0 z-50 flex items-center justify-center bg-gray-900/40 p-4 backdrop-blur-sm"
    @click="onBackdrop"
  >
    <div class="animate-pop-in w-full max-w-lg overflow-hidden rounded-2xl bg-white shadow-float">
      <!-- Header -->
      <div class="flex items-center justify-between border-b border-gray-200 px-5 py-4">
        <div class="flex items-center gap-2.5">
          <span
            class="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-primary-500 to-primary-700 text-white shadow-sm"
          >
            <Cloud class="h-4 w-4" :stroke-width="2.2" />
          </span>
          <div>
            <h2 class="text-[15px] font-semibold text-gray-800">添加智能体</h2>
            <p class="text-[12px] text-gray-400">注册 Dify 智能体以接入 Hermes Chat</p>
          </div>
        </div>
        <button
          @click="emit('close')"
          class="rounded-md p-1.5 text-gray-400 transition-colors hover:bg-gray-100 hover:text-gray-600"
        >
          <X class="h-4 w-4" />
        </button>
      </div>

      <!-- Body -->
      <div class="max-h-[70vh] overflow-y-auto px-5 py-4">
        <div class="space-y-4">
          <!-- Name -->
          <div>
            <label class="mb-1.5 block text-[13px] font-medium text-gray-700">
              智能体名称 <span class="text-red-500">*</span>
            </label>
            <input
              v-model="form.name"
              type="text"
              placeholder="例如：WeatherBot"
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm text-gray-800 outline-none transition-colors placeholder:text-gray-400 focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
            />
          </div>

          <!-- Description -->
          <div>
            <label class="mb-1.5 block text-[13px] font-medium text-gray-700">描述</label>
            <textarea
              v-model="form.description"
              rows="2"
              placeholder="简要描述该智能体的能力与用途"
              class="scrollbar-thin w-full resize-none rounded-lg border border-gray-200 px-3 py-2 text-sm text-gray-800 outline-none transition-colors placeholder:text-gray-400 focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
            />
          </div>

          <!-- Dify API Key -->
          <div>
            <label class="mb-1.5 block text-[13px] font-medium text-gray-700">
              Dify API Key <span class="text-red-500">*</span>
            </label>
            <input
              v-model="form.dify_api_key"
              type="password"
              placeholder="app-xxxxxxxxxxxxxxxx"
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm text-gray-800 outline-none transition-colors placeholder:text-gray-400 focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
            />
            <p class="mt-1 text-[11px] text-gray-400">在 Dify 应用「访问 API」页面获取。</p>
          </div>

          <!-- Dify API Base + User (two columns) -->
          <div class="grid grid-cols-2 gap-3">
            <div>
              <label class="mb-1.5 block text-[13px] font-medium text-gray-700">Dify API Base</label>
              <input
                v-model="form.dify_api_base"
                type="text"
                placeholder="https://api.dify.ai/v1"
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm text-gray-800 outline-none transition-colors placeholder:text-gray-400 focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
              />
            </div>
            <div>
              <label class="mb-1.5 block text-[13px] font-medium text-gray-700">Dify 用户标识</label>
              <input
                v-model="form.dify_user"
                type="text"
                placeholder="hermes-admin"
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm text-gray-800 outline-none transition-colors placeholder:text-gray-400 focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
              />
            </div>
          </div>

          <!-- Icon -->
          <div>
            <label class="mb-1.5 block text-[13px] font-medium text-gray-700">图标</label>
            <div class="flex gap-2">
              <button
                v-for="opt in iconOptions"
                :key="opt.key"
                @click="form.icon = opt.key"
                class="flex h-9 w-9 items-center justify-center rounded-lg border transition-colors"
                :class="
                  form.icon === opt.key
                    ? 'border-primary-400 bg-primary-50 text-primary-600'
                    : 'border-gray-200 text-gray-400 hover:bg-gray-50'
                "
              >
                <component :is="opt.comp" class="h-4 w-4" :stroke-width="2" />
              </button>
            </div>
          </div>

          <!-- Color -->
          <div>
            <label class="mb-1.5 block text-[13px] font-medium text-gray-700">主题色</label>
            <div class="flex flex-wrap gap-2">
              <button
                v-for="c in colorOptions"
                :key="c"
                @click="form.color = c"
                class="h-7 w-7 rounded-full ring-2 ring-offset-2 transition-transform hover:scale-110"
                :style="{ backgroundColor: c }"
                :class="form.color === c ? 'ring-gray-400' : 'ring-transparent'"
              />
            </div>
          </div>

          <!-- Error -->
          <div
            v-if="errorMsg"
            class="flex items-center gap-2 rounded-lg bg-red-50 px-3 py-2 text-[13px] text-red-600"
          >
            <X class="h-4 w-4 shrink-0" />
            <span>{{ errorMsg }}</span>
          </div>
        </div>
      </div>

      <!-- Footer -->
      <div class="flex items-center justify-end gap-2 border-t border-gray-200 px-5 py-4">
        <button
          @click="emit('close')"
          class="rounded-lg border border-gray-200 px-4 py-2 text-sm font-medium text-gray-600 transition-colors hover:bg-gray-50"
        >
          取消
        </button>
        <button
          @click="handleSubmit"
          :disabled="!canSubmit"
          class="flex items-center gap-1.5 rounded-lg bg-primary-600 px-4 py-2 text-sm font-medium text-white shadow-sm transition-all hover:bg-primary-700 active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-50"
        >
          <Loader2 v-if="submitting" class="h-4 w-4 animate-spin" />
          <Cloud v-else class="h-4 w-4" :stroke-width="2.2" />
          {{ submitting ? '注册中…' : '注册智能体' }}
        </button>
      </div>
    </div>
  </div>
</template>
