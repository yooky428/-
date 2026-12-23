<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import { errorMessage } from '@/api'
import { searchApi, type SearchResultItem } from '@/api/search'
import { knowledgeApi } from '@/api/knowledge'
import AppDialog from '@/components/ui/AppDialog.vue'
import AppIcon from '@/components/ui/AppIcon.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import { useToastStore } from '@/stores/toasts'

const props = defineProps<{ open: boolean }>()
const emit = defineEmits<{ close: [] }>()

const router = useRouter()
const toasts = useToastStore()
const mode = ref<'ask' | 'docs'>('ask')
const keyword = ref('')
const results = ref<SearchResultItem[]>([])
const loading = ref(false)
const error = ref('')
const selected = ref<SearchResultItem | null>(null)
const selectedContent = ref('')
const detailLoading = ref(false)
const inputRef = ref<HTMLInputElement | null>(null)
let searchTimer: number | undefined
let searchSeq = 0

const hasKeyword = computed(() => keyword.value.trim().length > 0)

function reset(): void {
  selected.value = null
  selectedContent.value = ''
  error.value = ''
  results.value = []
}

async function focusInput(): Promise<void> {
  await nextTick()
  inputRef.value?.focus()
}

function close(): void {
  emit('close')
}

function buildQuestion(): string {
  const selectedItem = selected.value
  if (!selectedItem) return keyword.value.trim()
  return `请根据《${selectedItem.document_title}》中“${selectedItem.section_title}”的片段，回答问题：${selectedItem.snippet.slice(0, 120)}`
}

function ask(question = keyword.value): void {
  const text = question.trim()
  if (!text) {
    toasts.push('请输入要提问的问题')
    return
  }
  emit('close')
  void router.push({ path: '/qa', query: { q: text } })
}

async function searchDocuments(): Promise<void> {
  const q = keyword.value.trim()
  if (!q) {
    results.value = []
    loading.value = false
    return
  }
  const seq = ++searchSeq
  loading.value = true
  error.value = ''
  try {
    const page = await searchApi.documents(q)
    if (seq !== searchSeq) return
    results.value = page.items
  } catch (err) {
    if (seq !== searchSeq) return
    results.value = []
    error.value = errorMessage(err, '搜索失败，请稍后重试')
  } finally {
    if (seq === searchSeq) loading.value = false
  }
}

function scheduleSearch(): void {
  if (searchTimer !== undefined) window.clearTimeout(searchTimer)
  if (mode.value !== 'docs') return
  searchTimer = window.setTimeout(() => {
    void searchDocuments()
  }, 240)
}

async function selectResult(item: SearchResultItem): Promise<void> {
  selected.value = item
  selectedContent.value = ''
  if (!item.section_id) {
    selectedContent.value = item.snippet
    return
  }
  detailLoading.value = true
  try {
    const section = await knowledgeApi.section(item.document_id, item.section_id)
    selectedContent.value = section.content ?? item.snippet
  } catch {
    selectedContent.value = item.snippet
  } finally {
    detailLoading.value = false
  }
}

function submit(): void {
  const q = keyword.value.trim()
  if (!q) return
  if (mode.value === 'ask') {
    ask(q)
    return
  }
  if (selected.value) {
    void selectResult(selected.value)
    return
  }
  void searchDocuments()
}

watch(
  () => props.open,
  (open) => {
    if (!open) return
    reset()
    void focusInput()
  },
)

watch([keyword, mode], () => {
  selected.value = null
  selectedContent.value = ''
  scheduleSearch()
})

onBeforeUnmount(() => {
  if (searchTimer !== undefined) window.clearTimeout(searchTimer)
})
</script>

<template>
  <AppDialog :open="open" title="全局搜索" subtitle="问答案或搜索可访问文档" @close="close">
    <div class="global-search">
      <div class="global-search-tabs" role="tablist" aria-label="搜索模式">
        <button
          type="button"
          role="tab"
          :aria-selected="mode === 'ask'"
          :class="['global-search-tab', { active: mode === 'ask' }]"
          @click="mode = 'ask'"
        >
          <AppIcon name="chat" :size="15" />
          问答案
        </button>
        <button
          type="button"
          role="tab"
          :aria-selected="mode === 'docs'"
          :class="['global-search-tab', { active: mode === 'docs' }]"
          @click="mode = 'docs'"
        >
          <AppIcon name="book" :size="15" />
          搜文档
        </button>
      </div>

      <div class="global-search-input">
        <AppIcon name="search" :size="16" />
        <input
          ref="inputRef"
          v-model="keyword"
          type="search"
          :placeholder="mode === 'ask' ? '输入问题，回车向知航提问…' : '输入文档标题、章节或正文关键词…'"
          maxlength="200"
          @keydown.enter.prevent="submit"
        />
        <button type="button" class="btn btn-primary btn-sm" :disabled="!hasKeyword" @click="submit">
          {{ mode === 'ask' ? '提问' : '搜索' }}
        </button>
      </div>

      <p class="global-search-hint">
        <template v-if="mode === 'ask'">回答会基于你有权限的知识库，并给出可追溯的引用。</template>
        <template v-else>仅搜索你当前有权限访问的成功文档；结果来自标题、章节和正文。</template>
      </p>

      <div v-if="mode === 'docs'" class="global-search-results">
        <div v-if="loading" class="global-search-state">正在搜索…</div>
        <div v-else-if="error" class="global-search-state error">{{ error }}</div>
        <EmptyState
          v-else-if="hasKeyword && !results.length"
          compact
          icon="search"
          title="没有找到匹配文档"
          description="换个关键词，或确认当前账号是否有对应知识库权限。"
        />
        <template v-else-if="results.length">
          <button
            v-for="item in results"
            :key="`${item.document_id}-${item.section_id ?? 'doc'}`"
            type="button"
            class="global-search-result"
            @click="selectResult(item)"
          >
            <span class="result-icon"><AppIcon name="file" :size="16" /></span>
            <span class="result-main">
              <strong>{{ item.document_title }}</strong>
              <span>
                {{ item.knowledge_base_name }}
                <template v-if="item.section_title"> · {{ item.section_title }}</template>
                <template v-if="item.page"> · 第 {{ item.page }} 页</template>
              </span>
              <span class="result-snippet">{{ item.snippet }}</span>
            </span>
          </button>
        </template>
        <div v-else class="global-search-state">输入关键词开始搜索文档。</div>
      </div>

      <div v-if="selected" class="global-search-detail">
        <div class="detail-head">
          <div>
            <p class="eyebrow">Source</p>
            <strong>{{ selected.document_title }}</strong>
            <span>{{ selected.knowledge_base_name }} · {{ selected.section_title || '文档内容' }}</span>
          </div>
          <button type="button" class="icon-btn" aria-label="关闭详情" @click="selected = null">
            <AppIcon name="close" :size="16" />
          </button>
        </div>
        <div v-if="detailLoading" class="global-search-state">正在读取章节原文…</div>
        <p v-else class="global-search-content">{{ selectedContent || selected.snippet }}</p>
        <div class="global-search-detail-actions">
          <button type="button" class="btn btn-secondary btn-sm" @click="ask(buildQuestion())">
            <AppIcon name="chat" :size="14" />
            用此片段提问
          </button>
        </div>
      </div>
    </div>
  </AppDialog>
</template>

<style scoped>
.global-search {
  display: grid;
  gap: 14px;
}

.global-search-tabs {
  display: flex;
  gap: 8px;
}

.global-search-tab {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 7px 12px;
  border: 1px solid var(--border);
  border-radius: 999px;
  background: var(--surface);
  color: var(--text-muted);
  cursor: pointer;
}

.global-search-tab.active {
  border-color: var(--accent);
  color: var(--accent);
  background: var(--accent-soft);
}

.global-search-input {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 10px;
  border: 1px solid var(--border);
  border-radius: 12px;
  background: var(--surface);
}

.global-search-input input {
  flex: 1;
  min-width: 0;
  border: 0;
  outline: 0;
  background: transparent;
  color: var(--text);
}

.global-search-hint {
  margin: 0;
  color: var(--text-muted);
  font-size: 12px;
}

.global-search-results {
  display: grid;
  gap: 8px;
  max-height: 360px;
  overflow: auto;
}

.global-search-result {
  display: flex;
  gap: 10px;
  width: 100%;
  padding: 10px;
  border: 1px solid var(--border);
  border-radius: 12px;
  background: var(--surface);
  color: inherit;
  text-align: left;
  cursor: pointer;
}

.global-search-result:hover {
  border-color: var(--accent);
}

.result-icon {
  flex: 0 0 auto;
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  border-radius: 9px;
  color: var(--accent);
  background: var(--accent-soft);
}

.result-main {
  display: grid;
  gap: 3px;
  min-width: 0;
}

.result-main > span {
  color: var(--text-muted);
  font-size: 12px;
}

.result-snippet {
  overflow: hidden;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
}

.global-search-state {
  padding: 18px 0;
  color: var(--text-muted);
  text-align: center;
}

.global-search-state.error {
  color: var(--danger);
}

.global-search-detail {
  display: grid;
  gap: 10px;
  padding: 12px;
  border: 1px solid var(--border);
  border-radius: 12px;
  background: var(--surface-muted, var(--surface));
}

.detail-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}

.detail-head > div {
  display: grid;
  gap: 3px;
}

.detail-head span {
  color: var(--text-muted);
  font-size: 12px;
}

.global-search-content {
  max-height: 220px;
  margin: 0;
  overflow: auto;
  white-space: pre-wrap;
  line-height: 1.65;
}

.global-search-detail-actions {
  display: flex;
  justify-content: flex-end;
}
</style>
