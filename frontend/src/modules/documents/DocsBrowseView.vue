<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { errorMessage } from '@/api'
import { knowledgeApi } from '@/api/knowledge'
import AppIcon from '@/components/ui/AppIcon.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import { useToastStore } from '@/stores/toasts'
import type {
  DocumentItem,
  DocumentSection,
  KnowledgeBase,
} from '@/types/knowledge'

const toasts = useToastStore()
const knowledgeBases = ref<KnowledgeBase[]>([])
const selectedKbId = ref<number | null>(null)
const documents = ref<DocumentItem[]>([])
const selectedDocumentId = ref<number | null>(null)
const sections = ref<DocumentSection[]>([])
const selectedSectionId = ref<number | null>(null)
const sectionContent = ref('')
const keyword = ref('')
const pendingKeyword = ref('')
const loadingKbs = ref(false)
const loadingDocs = ref(false)
const loadingSections = ref(false)
const loadingContent = ref(false)

const selectedDocument = computed(
  () => documents.value.find((item) => item.id === selectedDocumentId.value) ?? null,
)
const selectedSection = computed(
  () => sections.value.find((item) => item.id === selectedSectionId.value) ?? null,
)

async function loadKnowledgeBases(): Promise<void> {
  loadingKbs.value = true
  try {
    const page = await knowledgeApi.knowledgeBases({ scope: 'accessible', page_size: 100 })
    knowledgeBases.value = page.items
    if (!selectedKbId.value && page.items[0]) {
      selectedKbId.value = page.items[0].id
      await loadDocuments()
    }
  } catch (error) {
    toasts.error(errorMessage(error, '知识库加载失败'))
  } finally {
    loadingKbs.value = false
  }
}

async function selectKnowledgeBase(kbId: number): Promise<void> {
  selectedKbId.value = kbId
  selectedDocumentId.value = null
  selectedSectionId.value = null
  sectionContent.value = ''
  pendingKeyword.value = ''
  keyword.value = ''
  await loadDocuments()
}

async function loadDocuments(): Promise<void> {
  const kbId = selectedKbId.value
  if (!kbId) return
  loadingDocs.value = true
  try {
    const page = await knowledgeApi.kbDocuments(kbId, {
      status: 'success',
      q: pendingKeyword.value.trim() || undefined,
      page_size: 100,
    })
    documents.value = page.items
    if (!selectedDocumentId.value && page.items[0]) {
      await selectDocument(page.items[0].id)
    }
  } catch (error) {
    toasts.error(errorMessage(error, '文档加载失败'))
  } finally {
    loadingDocs.value = false
  }
}

async function selectDocument(documentId: number): Promise<void> {
  selectedDocumentId.value = documentId
  selectedSectionId.value = null
  sections.value = []
  sectionContent.value = ''
  loadingSections.value = true
  try {
    const page = await knowledgeApi.sections(documentId, 1, 200)
    sections.value = page.items
    if (page.items[0]) await selectSection(documentId, page.items[0].id)
  } catch (error) {
    toasts.error(errorMessage(error, '章节加载失败'))
  } finally {
    loadingSections.value = false
  }
}

async function selectSection(documentId: number, sectionId: number): Promise<void> {
  selectedSectionId.value = sectionId
  loadingContent.value = true
  try {
    const section = await knowledgeApi.section(documentId, sectionId)
    sectionContent.value = section.content ?? ''
  } catch (error) {
    toasts.error(errorMessage(error, '章节内容加载失败'))
  } finally {
    loadingContent.value = false
  }
}

function applySearch(): void {
  pendingKeyword.value = keyword.value
  void loadDocuments()
}

function clearSearch(): void {
  keyword.value = ''
  pendingKeyword.value = ''
  void loadDocuments()
}

onMounted(() => {
  void loadKnowledgeBases()
})
</script>

<template>
  <div class="browse-layout">
    <aside class="card browse-aside">
      <div class="card-head">
        <div>
          <p class="eyebrow">Knowledge</p>
          <h3>知识库</h3>
        </div>
        <span class="badge badge-soft">只读</span>
      </div>
      <div v-if="loadingKbs" class="browse-empty">加载中…</div>
      <template v-else>
        <button
          v-for="kb in knowledgeBases"
          :key="kb.id"
          type="button"
          :class="['browse-nav-item', { active: selectedKbId === kb.id }]"
          @click="selectKnowledgeBase(kb.id)"
        >
          <span class="browse-nav-icon"><AppIcon name="layers" :size="16" /></span>
          <span>
            <strong>{{ kb.name }}</strong>
            <small>{{ kb.document_count }} 份文档</small>
          </span>
        </button>
      </template>
      <EmptyState
        v-if="!loadingKbs && !knowledgeBases.length"
        compact
        icon="layers"
        title="暂无知识库"
        description="授权后显示可浏览范围。"
      />
    </aside>

    <section class="card browse-main">
      <div class="browse-toolbar">
        <label class="search-shell">
          <AppIcon name="search" :size="15" />
          <input
            v-model="keyword"
            type="search"
            placeholder="搜索文档标题…"
            maxlength="200"
            @keydown.enter.prevent="applySearch"
          />
        </label>
        <button type="button" class="btn btn-secondary btn-sm" @click="applySearch">搜索</button>
        <button
          v-if="pendingKeyword"
          type="button"
          class="btn btn-ghost btn-sm"
          @click="clearSearch"
        >
          清除
        </button>
      </div>

      <div class="browse-columns">
        <div class="browse-doc-list">
          <div v-if="loadingDocs" class="browse-empty">加载中…</div>
          <template v-else>
            <button
              v-for="document in documents"
              :key="document.id"
              type="button"
              :class="['browse-doc-item', { active: selectedDocumentId === document.id }]"
              @click="selectDocument(document.id)"
            >
              <span class="browse-doc-icon"><AppIcon name="file" :size="15" /></span>
              <span>
                <strong>{{ document.title }}</strong>
                <small>{{ document.doc_type }} · {{ document.version }} · {{ document.owner_name }}</small>
              </span>
            </button>
          </template>
          <EmptyState
            v-if="!loadingDocs && !documents.length"
            compact
            icon="file"
            title="暂无文档"
            description="当前知识库还没有成功解析的文档。"
          />
        </div>

        <div class="browse-content">
          <div v-if="loadingSections" class="browse-empty">章节加载中…</div>
          <template v-else-if="selectedDocument">
            <div class="browse-content-head">
              <div>
                <p class="eyebrow">Document</p>
                <h3>{{ selectedDocument.title }}</h3>
                <p>
                  {{ selectedDocument.knowledge_base_name }} · {{ selectedDocument.version }} ·
                  负责人 {{ selectedDocument.owner_name }}
                </p>
              </div>
            </div>
            <nav v-if="sections.length" class="browse-section-nav" aria-label="章节列表">
              <button
                v-for="section in sections"
                :key="section.id"
                type="button"
                :class="['browse-section-item', { active: selectedSectionId === section.id }]"
                @click="selectSection(selectedDocument.id, section.id)"
              >
                {{ section.title || '未命名章节' }}
                <small v-if="section.page_from">
                  第 {{ section.page_from }}<template v-if="section.page_to">–{{ section.page_to }}</template> 页
                </small>
              </button>
            </nav>
            <div v-if="selectedSection" class="browse-section-body">
              <div class="browse-section-title">
                <h4>{{ selectedSection.title || '未命名章节' }}</h4>
                <span v-if="selectedSection.page_from">第 {{ selectedSection.page_from }} 页</span>
              </div>
              <div v-if="loadingContent" class="browse-empty">正文加载中…</div>
              <p v-else class="browse-content-text">{{ sectionContent || '该章节暂无文本内容。' }}</p>
            </div>
            <EmptyState
              v-else
              compact
              icon="book"
              title="选择章节查看正文"
              description="客服可在此只读浏览章节内容，不支持上传、替换或删除。"
            />
          </template>
          <EmptyState
            v-else
            icon="book"
            title="选择知识库开始浏览"
            description="客服可在此只读浏览章节内容，不支持上传、替换或删除。"
          />
        </div>
      </div>
    </section>
  </div>
</template>
