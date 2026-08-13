<script setup>
import {
  Terminal,
  FileText,
  Globe,
  Brain,
  Wrench,
  MessageSquareText,
  Clock,
  Smartphone,
} from 'lucide-vue-next'

const emit = defineEmits(['quick-action'])

// Conversation-style entry points that map to Hermes Agent's real toolset.
// Each card sends a natural-language prompt; Hermes triggers the right tool.
const capabilityCards = [
  {
    key: 'terminal',
    icon: Terminal,
    title: '终端 / 命令执行',
    desc: '在宿主机或容器里跑命令：查镜像、看进程、部署服务',
    prompt: '帮我列出当前宿主机上正在运行的 Docker 容器',
    accent: 'from-slate-500 to-slate-700',
  },
  {
    key: 'files',
    icon: FileText,
    title: '文件读写',
    desc: '读取、搜索、修改本机文件与目录',
    prompt: '帮我读取 /opt/data/SOUL.md 的内容并总结',
    accent: 'from-emerald-500 to-emerald-700',
  },
  {
    key: 'browser',
    icon: Globe,
    title: '浏览器 / 联网搜索',
    desc: '打开网页、查资料、做网页自动化操作',
    prompt: '帮我用浏览器查一下今天 AI 领域的重要新闻',
    accent: 'from-sky-500 to-sky-700',
  },
  {
    key: 'skills',
    icon: Wrench,
    title: '技能 / MCP 工具',
    desc: '调用已安装的技能与外部 MCP 服务',
    prompt: '你当前有哪些可用的技能和工具？列一下',
    accent: 'from-amber-500 to-amber-700',
  },
  {
    key: 'memory',
    icon: Brain,
    title: '长期记忆',
    desc: '记住你的偏好与上下文，跨会话延续',
    prompt: '你还记得我之前跟你聊过什么吗？',
    accent: 'from-violet-500 to-violet-700',
  },
  {
    key: 'tasks',
    icon: Clock,
    title: '定时任务',
    desc: '创建周期性或单次的后台任务',
    prompt: '帮我创建一个定时任务：每天早上 9 点提醒我看今日待办',
    accent: 'from-rose-500 to-rose-700',
  },
]

const quickPrompts = [
  { label: '查 Docker 镜像', prompt: '列出本机所有的 Docker 镜像' },
  { label: '读一个文件', prompt: '读取当前目录下的 README 并告诉我项目是做什么的' },
  { label: '联网搜资料', prompt: '搜索并总结一下 vLLM 工具调用的最新用法' },
  { label: '我的技能清单', prompt: '你有哪些技能和能力？' },
]

function pickCard(card) {
  emit('quick-action', { prompt: card.prompt, agentId: 'hermes' })
}

function pickQuick(q) {
  emit('quick-action', { prompt: q.prompt, agentId: 'hermes' })
}
</script>

<template>
  <div class="flex flex-1 flex-col items-center overflow-y-auto px-6 py-10">
    <!-- Logo + heading -->
    <div class="mb-7 flex flex-col items-center">
      <div
        class="flex h-16 w-16 items-center justify-center rounded-2xl bg-gradient-to-br from-primary-400 to-primary-700 shadow-glow"
      >
        <MessageSquareText class="h-9 w-9 text-white" :stroke-width="1.8" />
      </div>
    </div>

    <h1 class="text-center text-2xl font-semibold tracking-tight text-gray-800">
      用对话驱动 Hermes Agent 的全部能力
    </h1>
    <p class="mt-2 max-w-xl text-center text-sm text-gray-400">
      不需要菜单和按钮——直接告诉它你想做什么。下面这些能力都是对话触发、由 Agent 自动调用工具完成。
    </p>

    <!-- Capability cards -->
    <div class="mt-9 grid w-full max-w-3xl grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
      <button
        v-for="card in capabilityCards"
        :key="card.key"
        @click="pickCard(card)"
        class="group flex flex-col items-start rounded-xl border border-gray-200 bg-white p-4 text-left shadow-sm transition-all hover:-translate-y-0.5 hover:border-primary-300 hover:shadow-md"
      >
        <div
          class="mb-3 flex h-9 w-9 items-center justify-center rounded-lg bg-gradient-to-br text-white shadow-sm"
          :class="card.accent"
        >
          <component :is="card.icon" class="h-5 w-5" :stroke-width="2" />
        </div>
        <p class="text-[14px] font-semibold text-gray-800">{{ card.title }}</p>
        <p class="mt-1 text-[12px] leading-relaxed text-gray-400">{{ card.desc }}</p>
      </button>
    </div>

    <!-- Quick prompts -->
    <div class="mt-8 flex max-w-3xl flex-wrap items-center justify-center gap-2.5">
      <button
        v-for="q in quickPrompts"
        :key="q.label"
        @click="pickQuick(q)"
        class="flex items-center gap-1.5 rounded-full border border-gray-200 bg-white px-3.5 py-1.5 text-[13px] text-gray-600 shadow-sm transition-all hover:-translate-y-0.5 hover:border-primary-300 hover:bg-primary-50 hover:text-primary-600"
      >
        <span>{{ q.label }}</span>
      </button>
    </div>

    <p class="mt-10 text-center text-[12px] text-gray-300">
      所有功能均以对话形式提供 · 由 Hermes Agent 驱动
    </p>
  </div>
</template>
