<script setup>
import { ref, computed } from 'vue'
import { Cloud, ChevronDown, LogOut, Settings, Bot } from 'lucide-vue-next'
import { store, doLogout, toggleAgentPanel } from '../store'

defineProps({
  activeTab: { type: String, default: 'chat' },
})
const emit = defineEmits(['switch-tab'])

const menuOpen = ref(false)

const userInitial = computed(() => {
  const name = store.user?.name || store.user?.email || ''
  return name.charAt(0).toUpperCase() || 'U'
})

const userDisplayName = computed(() => store.user?.name || store.user?.email || '用户')
const userSubtitle = computed(() => store.user?.email || '')

async function handleLogout() {
  menuOpen.value = false
  await doLogout()
}
</script>

<template>
  <header
    class="flex h-14 shrink-0 items-center justify-between border-b border-gray-200 bg-white px-4 lg:px-6"
  >
    <!-- Left: logo + platform name -->
    <div class="flex items-center gap-2.5">
      <div
        class="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-primary-500 to-primary-700 shadow-sm"
      >
        <Cloud class="h-5 w-5 text-white" :stroke-width="2.2" />
      </div>
      <span class="select-none text-[15px] font-semibold text-gray-800">
        Hermes AI 智能体平台
      </span>
    </div>

    <!-- Center: single active page indicator + agent panel toggle -->
    <nav class="hidden items-center gap-1 md:flex">
      <button
        @click="emit('switch-tab', 'chat')"
        class="relative rounded-md px-3.5 py-1.5 text-sm font-medium transition-colors"
        :class="
          activeTab === 'chat'
            ? 'text-primary-600'
            : 'text-gray-500 hover:text-gray-800'
        "
      >
        Hermes Chat
        <span
          v-if="activeTab === 'chat'"
          class="absolute -bottom-[13px] left-1/2 h-[2.5px] w-7 -translate-x-1/2 rounded-full bg-primary-600"
        />
      </button>

      <button
        @click="emit('switch-tab', 'agents')"
        class="relative rounded-md px-3.5 py-1.5 text-sm font-medium transition-colors"
        :class="
          activeTab === 'agents'
            ? 'text-primary-600'
            : 'text-gray-500 hover:text-gray-800'
        "
      >
        <span class="flex items-center gap-1">
          <Bot class="h-3.5 w-3.5" />
          智能体
        </span>
        <span
          v-if="activeTab === 'agents'"
          class="absolute -bottom-[13px] left-1/2 h-[2.5px] w-7 -translate-x-1/2 rounded-full bg-primary-600"
        />
      </button>
    </nav>

    <!-- Right: actions + user -->
    <div class="flex items-center gap-3">
      <!-- 搜索 / 通知占位按钮：当前无后端支持，先隐藏 -->
      <!--
      <button
        class="hidden h-9 w-9 items-center justify-center rounded-full text-gray-500 transition-colors hover:bg-gray-100 hover:text-gray-700 sm:flex"
        title="搜索"
      >
        <Search class="h-[18px] w-[18px]" />
      </button>
      <button
        class="relative hidden h-9 w-9 items-center justify-center rounded-full text-gray-500 transition-colors hover:bg-gray-100 hover:text-gray-700 sm:flex"
        title="通知"
      >
        <Bell class="h-[18px] w-[18px]" />
        <span class="absolute right-2 top-2 h-1.5 w-1.5 rounded-full bg-red-500" />
      </button>
      <div class="mx-1 hidden h-5 w-px bg-gray-200 sm:block" />
      -->

      <!-- User profile dropdown -->
      <div class="relative">
        <button
          @click="menuOpen = !menuOpen"
          class="flex cursor-pointer items-center gap-2 rounded-full py-1 pl-1 pr-2.5 transition-colors hover:bg-gray-100"
        >
          <div
            class="flex h-7 w-7 items-center justify-center rounded-full bg-gradient-to-br from-primary-400 to-primary-600 text-xs font-semibold text-white"
          >
            {{ userInitial }}
          </div>
          <div class="hidden text-left leading-tight sm:block">
            <p class="text-[13px] font-medium text-gray-700">{{ userDisplayName }}</p>
            <p class="text-[11px] text-gray-400">{{ userSubtitle || '已登录' }}</p>
          </div>
          <ChevronDown
            class="hidden h-4 w-4 text-gray-400 transition-transform sm:block"
            :class="{ 'rotate-180': menuOpen }"
          />
        </button>

        <transition
          enter-active-class="transition ease-out duration-100"
          enter-from-class="transform opacity-0 scale-95"
          enter-to-class="transform opacity-100 scale-100"
          leave-active-class="transition ease-in duration-75"
          leave-from-class="transform opacity-100 scale-100"
          leave-to-class="transform opacity-0 scale-95"
        >
          <div
            v-if="menuOpen"
            class="absolute right-0 top-full z-50 mt-2 w-44 rounded-lg border border-gray-200 bg-white py-1 shadow-lg"
          >
            <button
              class="flex w-full items-center gap-2 px-4 py-2 text-left text-sm text-gray-700 transition-colors hover:bg-gray-50"
              @click="menuOpen = false"
            >
              <Settings class="h-4 w-4 text-gray-400" />
              个人设置
            </button>
            <div class="my-1 border-t border-gray-100" />
            <button
              class="flex w-full items-center gap-2 px-4 py-2 text-left text-sm text-red-600 transition-colors hover:bg-red-50"
              @click="handleLogout"
            >
              <LogOut class="h-4 w-4" />
              退出登录
            </button>
          </div>
        </transition>

        <!-- Click outside to close -->
        <div
          v-if="menuOpen"
          class="fixed inset-0 z-40"
          @click="menuOpen = false"
        />
      </div>
    </div>
  </header>
</template>
