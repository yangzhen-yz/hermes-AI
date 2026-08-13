<script setup>
import { ref } from 'vue'
import { LogIn } from 'lucide-vue-next'
import { doLogin, store } from '../store'

const emit = defineEmits(['logged-in'])

const email = ref('')
const password = ref('')
const localError = ref('')
const submitting = ref(false)

async function handleSubmit() {
  if (!email.value.trim() || !password.value) {
    localError.value = '请输入邮箱和密码'
    return
  }
  localError.value = ''
  submitting.value = true
  try {
    await doLogin(email.value.trim(), password.value)
    emit('logged-in')
  } catch (e) {
    localError.value = e.message || '登录失败'
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="flex h-screen w-screen items-center justify-center bg-canvas">
    <div
      class="w-full max-w-sm rounded-2xl border border-gray-200 bg-white p-8 shadow-xl"
    >
      <div class="mb-6 flex flex-col items-center">
        <div
          class="flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-primary-400 to-primary-700 shadow-glow"
        >
          <LogIn class="h-7 w-7 text-white" :stroke-width="1.8" />
        </div>
        <h1 class="mt-4 text-xl font-semibold text-gray-800">Hermes Chat</h1>
        <p class="mt-1 text-sm text-gray-400">使用 Dify 账号登录</p>
      </div>

      <form @submit.prevent="handleSubmit" class="space-y-4">
        <div>
          <label class="mb-1 block text-xs font-medium text-gray-500">邮箱 / 用户名</label>
          <input
            v-model="email"
            type="text"
            placeholder="name@example.com"
            class="w-full rounded-xl border border-gray-200 bg-gray-50 px-3.5 py-2.5 text-sm text-gray-800 outline-none transition-colors placeholder:text-gray-300 focus:border-primary-400 focus:bg-white focus:ring-2 focus:ring-primary-100"
          />
        </div>
        <div>
          <label class="mb-1 block text-xs font-medium text-gray-500">密码</label>
          <input
            v-model="password"
            type="password"
            placeholder="••••••••"
            class="w-full rounded-xl border border-gray-200 bg-gray-50 px-3.5 py-2.5 text-sm text-gray-800 outline-none transition-colors placeholder:text-gray-300 focus:border-primary-400 focus:bg-white focus:ring-2 focus:ring-primary-100"
          />
        </div>

        <p v-if="localError" class="text-xs text-red-500">{{ localError }}</p>
        <p v-else-if="store.error" class="text-xs text-red-500">{{ store.error }}</p>

        <button
          type="submit"
          :disabled="submitting"
          class="flex w-full items-center justify-center gap-2 rounded-xl bg-primary-600 py-2.5 text-sm font-medium text-white shadow-sm transition-all hover:bg-primary-700 active:scale-[0.99] disabled:cursor-not-allowed disabled:opacity-60"
        >
          <span v-if="submitting">登录中...</span>
          <span v-else>登录</span>
        </button>
      </form>
    </div>
  </div>
</template>
