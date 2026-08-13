<script setup>
import { ref, onMounted, computed } from 'vue'
import { marked } from 'marked'
import {
  Sparkles,
  Upload,
  Search,
  Trash2,
  Box,
  X,
  Info,
} from 'lucide-vue-next'
import * as api from '../api'
import { showError } from '../store'

const installed = ref([])
const loading = ref(false)
const search = ref('')
const showUpload = ref(false)
const uploadFile = ref(null)
const uploadCategory = ref('custom')
const uploading = ref(false)

// Detail drawer
const showDetail = ref(false)
const detail = ref(null)
const detailHtml = ref('')
const detailLoading = ref(false)

const filteredInstalled = computed(() => {
  const kw = search.value.trim().toLowerCase()
  if (!kw) return installed.value
  return installed.value.filter(
    (s) =>
      (s.name || '').toLowerCase().includes(kw) ||
      (s.description || '').toLowerCase().includes(kw) ||
      (s.category || '').toLowerCase().includes(kw),
  )
})

async function loadInstalled() {
  loading.value = true
  try {
    const r = await api.getSkills()
    installed.value = r.skills || []
  } catch (e) {
    showError('加载技能失败: ' + e.message)
  } finally {
    loading.value = false
  }
}

async function openDetail(s) {
  showDetail.value = true
  detail.value = null
  detailHtml.value = ''
  detailLoading.value = true
  try {
    const [category, name] = api.splitSkillPath(s.path)
    const d = await api.getSkillDetail(category, name)
    detail.value = d
    // 优先展示中文正文（content_zh，若构建期生成过），否则英文原文。
    const body = d.content_zh || d.content || ''
    detailHtml.value = marked.parse(body || '', { breaks: true })
  } catch (e) {
    showError('加载技能详情失败: ' + e.message)
  } finally {
    detailLoading.value = false
  }
}

function onFileChange(e) {
  uploadFile.value = e.target.files?.[0] || null
}

async function handleUpload() {
  if (!uploadFile.value) return
  uploading.value = true
  try {
    await api.uploadSkill(uploadFile.value, uploadCategory.value)
    showUpload.value = false
    uploadFile.value = null
    await loadInstalled()
  } catch (e) {
    showError('上传失败: ' + e.message)
  } finally {
    uploading.value = false
  }
}

async function handleDelete(s) {
  if (!confirm(`确定删除技能 "${s.name}" ？`)) return
  const [category, name] = api.splitSkillPath(s.path)
  try {
    await api.deleteSkill(category, name)
    await loadInstalled()
  } catch (e) {
    showError('删除失败: ' + e.message)
  }
}

onMounted(loadInstalled)
</script>

<template>
  <div class="flex h-full flex-col bg-canvas">
    <!-- Header -->
    <div class="flex h-14 shrink-0 items-center justify-between border-b border-gray-200 bg-white px-6">
      <div class="flex items-center gap-2">
        <Sparkles class="h-5 w-5 text-primary-600" />
        <h1 class="text-base font-semibold text-gray-800">技能</h1>
      </div>
      <button
        @click="showUpload = true"
        class="flex items-center gap-1.5 rounded-lg bg-primary-600 px-3 py-1.5 text-sm font-medium text-white shadow-sm transition-colors hover:bg-primary-700"
      >
        <Upload class="h-4 w-4" />
        上传技能
      </button>
    </div>

    <!-- Sub-header -->
    <div class="flex shrink-0 items-center justify-between border-b border-gray-200 bg-white px-6 py-2.5">
      <span class="text-sm font-medium text-gray-700">已安装技能</span>
      <div class="w-64">
        <div class="relative">
          <Search class="absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-gray-400" />
          <input
            v-model="search"
            type="text"
            placeholder="搜索技能"
            class="w-full rounded-lg border border-gray-200 bg-white py-1.5 pl-8 pr-2.5 text-[13px] outline-none focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
          />
        </div>
      </div>
    </div>

    <!-- Content -->
    <div class="flex-1 overflow-y-auto p-6">
      <!-- Installed -->
      <div class="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
        <div
          v-for="s in filteredInstalled"
          :key="s.name"
          @click="openDetail(s)"
          class="group relative cursor-pointer rounded-xl border border-gray-200 bg-white p-4 transition-shadow hover:border-primary-300 hover:shadow-md"
        >
          <div class="mb-2 flex items-start justify-between">
            <div class="flex h-9 w-9 items-center justify-center rounded-lg bg-primary-50">
              <Box class="h-4.5 w-4.5 text-primary-600" />
            </div>
            <button
              @click.stop="handleDelete(s)"
              class="rounded p-1 text-gray-300 opacity-0 transition-opacity hover:bg-red-50 hover:text-red-500 group-hover:opacity-100"
              title="删除技能"
            >
              <Trash2 class="h-4 w-4" />
            </button>
          </div>
          <h3 class="mb-1 text-sm font-semibold text-gray-800">{{ s.name }}</h3>
          <p class="mb-2 line-clamp-2 text-xs text-gray-500">{{ s.description }}</p>
          <div class="flex flex-wrap items-center gap-1">
            <span
              v-if="s.category"
              class="rounded-full bg-gray-100 px-2 py-0.5 text-[11px] text-gray-500"
            >{{ s.category }}</span>
            <span
              v-for="t in (s.tags || []).slice(0, 2)"
              :key="t"
              class="rounded-full bg-primary-50 px-2 py-0.5 text-[11px] text-primary-600"
            >{{ t }}</span>
            <span class="ml-auto inline-flex items-center gap-0.5 text-[11px] text-primary-500">
              <Info class="h-3 w-3" /> 详情
            </span>
          </div>
        </div>
        <div v-if="!loading && filteredInstalled.length === 0" class="col-span-full py-16 text-center text-sm text-gray-400">
          暂无已安装技能
        </div>
      </div>

    </div>

    <!-- Upload modal -->
    <Transition name="fade">
      <div
        v-if="showUpload"
        class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
        @click.self="showUpload = false"
      >
        <div class="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl">
          <div class="mb-4 flex items-center justify-between">
            <h2 class="text-base font-semibold text-gray-800">上传技能</h2>
            <button @click="showUpload = false" class="rounded p-1 text-gray-400 hover:bg-gray-100">
              <X class="h-5 w-5" />
            </button>
          </div>
          <div class="space-y-4">
            <div>
              <label class="mb-1.5 block text-xs font-medium text-gray-500">技能文件（.zip 或 SKILL.md）</label>
              <input
                type="file"
                accept=".zip,.md"
                @change="onFileChange"
                class="block w-full text-sm text-gray-500 file:mr-3 file:rounded-lg file:border-0 file:bg-primary-50 file:px-3 file:py-1.5 file:text-sm file:font-medium file:text-primary-600 hover:file:bg-primary-100"
              />
            </div>
            <div>
              <label class="mb-1.5 block text-xs font-medium text-gray-500">分类</label>
              <input
                v-model="uploadCategory"
                type="text"
                placeholder="custom"
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm outline-none focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
              />
            </div>
          </div>
          <div class="mt-6 flex justify-end gap-2">
            <button
              @click="showUpload = false"
              class="rounded-lg px-4 py-2 text-sm font-medium text-gray-600 hover:bg-gray-100"
            >取消</button>
            <button
              @click="handleUpload"
              :disabled="!uploadFile || uploading"
              class="rounded-lg bg-primary-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-primary-700 disabled:opacity-50"
            >{{ uploading ? '上传中…' : '上传' }}</button>
          </div>
        </div>
      </div>
    </Transition>

    <!-- Detail drawer -->
    <Transition name="fade">
      <div
        v-if="showDetail"
        class="fixed inset-0 z-50 flex justify-end bg-black/40"
        @click.self="showDetail = false"
      >
        <div class="flex h-full w-full max-w-lg flex-col bg-white shadow-2xl">
          <!-- Header -->
          <div class="flex shrink-0 items-start justify-between border-b border-gray-200 px-5 py-4">
            <div class="min-w-0">
              <div class="mb-1 flex items-center gap-2">
                <h2 class="truncate text-base font-semibold text-gray-800">
                  {{ detail?.name || '技能详情' }}
                </h2>
                <span
                  v-if="detail?.offline"
                  class="rounded-full bg-green-50 px-2 py-0.5 text-[11px] font-medium text-green-600"
                >内网可用</span>
                <span
                  v-else
                  class="rounded-full bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-600"
                >需联网</span>
              </div>
              <p v-if="detail?.description_zh || detail?.description" class="text-xs text-gray-500">
                {{ detail.description_zh || detail.description }}
              </p>
            </div>
            <button
              @click="showDetail = false"
              class="ml-3 shrink-0 rounded p-1 text-gray-400 hover:bg-gray-100"
            >
              <X class="h-5 w-5" />
            </button>
          </div>

          <!-- Meta -->
          <div v-if="detail" class="flex shrink-0 flex-wrap gap-2 border-b border-gray-100 px-5 py-3">
            <span
              v-if="detail.category"
              class="rounded-md bg-gray-100 px-2 py-1 text-[11px] text-gray-600"
            >分类：{{ detail.category }}</span>
            <span
              v-if="detail.version"
              class="rounded-md bg-gray-100 px-2 py-1 text-[11px] text-gray-600"
            >版本：{{ detail.version }}</span>
            <span
              v-if="detail.author"
              class="rounded-md bg-gray-100 px-2 py-1 text-[11px] text-gray-600"
            >作者：{{ detail.author }}</span>
            <span
              v-if="detail.platforms"
              class="rounded-md bg-gray-100 px-2 py-1 text-[11px] text-gray-600"
            >平台：{{ Array.isArray(detail.platforms) ? detail.platforms.join(', ') : detail.platforms }}</span>
            <span
              v-for="t in (detail.tags || [])"
              :key="t"
              class="rounded-md bg-primary-50 px-2 py-1 text-[11px] text-primary-600"
            >{{ t }}</span>
          </div>

          <!-- Body (rendered SKILL.md) -->
          <div class="flex-1 overflow-y-auto px-5 py-4">
            <div v-if="detailLoading" class="py-16 text-center text-sm text-gray-400">
              加载中…
            </div>
            <div v-else>
              <div
                v-if="detail?.zh_summary"
                class="mb-4 rounded-lg border border-primary-100 bg-primary-50/60 p-3 text-[13px] leading-relaxed text-gray-700"
              >
                <span class="mb-1 block text-[11px] font-medium text-primary-600">中文简介</span>
                {{ detail.zh_summary }}
              </div>
              <article class="skill-md" v-html="detailHtml"></article>
            </div>
          </div>
        </div>
      </div>
    </Transition>
  </div>
</template>

<style scoped>
.skill-md {
  font-size: 13px;
  line-height: 1.7;
  color: #374151;
  word-break: break-word;
}
.skill-md :deep(h1) {
  font-size: 17px;
  font-weight: 700;
  margin: 18px 0 10px;
  color: #111827;
}
.skill-md :deep(h2) {
  font-size: 15px;
  font-weight: 600;
  margin: 16px 0 8px;
  color: #1f2937;
}
.skill-md :deep(h3) {
  font-size: 13.5px;
  font-weight: 600;
  margin: 12px 0 6px;
  color: #374151;
}
.skill-md :deep(p) {
  margin: 8px 0;
}
.skill-md :deep(ul),
.skill-md :deep(ol) {
  margin: 8px 0;
  padding-left: 20px;
}
.skill-md :deep(li) {
  margin: 3px 0;
}
.skill-md :deep(code) {
  background: #f3f4f6;
  border-radius: 4px;
  padding: 1px 5px;
  font-size: 12px;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  color: #b91c1c;
}
.skill-md :deep(pre) {
  background: #111827;
  color: #e5e7eb;
  border-radius: 8px;
  padding: 12px 14px;
  overflow-x: auto;
  margin: 10px 0;
}
.skill-md :deep(pre code) {
  background: transparent;
  color: inherit;
  padding: 0;
  font-size: 12px;
}
.skill-md :deep(a) {
  color: #2563eb;
  text-decoration: underline;
}
.skill-md :deep(blockquote) {
  border-left: 3px solid #d1d5db;
  padding-left: 12px;
  color: #6b7280;
  margin: 10px 0;
}
.skill-md :deep(strong) {
  color: #111827;
  font-weight: 600;
}
.skill-md :deep(table) {
  border-collapse: collapse;
  margin: 10px 0;
  font-size: 12px;
}
.skill-md :deep(th),
.skill-md :deep(td) {
  border: 1px solid #e5e7eb;
  padding: 5px 9px;
}
</style>
