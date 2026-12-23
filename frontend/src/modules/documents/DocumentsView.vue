<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { errorMessage } from '@/api'
import { downloadDocument, knowledgeApi } from '@/api/knowledge'
import AppDialog from '@/components/ui/AppDialog.vue'
import AppDrawer from '@/components/ui/AppDrawer.vue'
import AppIcon from '@/components/ui/AppIcon.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import UserAvatar from '@/components/ui/UserAvatar.vue'
import type { IconName } from '@/components/ui/icons'
import { useAuthStore } from '@/stores/auth'
import { useToastStore } from '@/stores/toasts'
import type {
  DocumentItem,
  DocumentSection,
  DocumentStatus,
  DocumentSummary,
  DocumentType,
  KnowledgeBase,
  ProcessingJob,
} from '@/types/knowledge'

const PAGE_SIZE = 20
const MAX_UPLOAD_BYTES = 50 * 1024 * 1024
const ALLOWED_EXTENSIONS = ['pdf', 'docx', 'md']
const EMPTY_SUMMARY: DocumentSummary = {
  total: 0,
  pending: 0,
  parsing: 0,
  success: 0,
  failed: 0,
}
const STATUS_META: Record<DocumentStatus, { label: string; badge: string; icon: IconName }> = {
  success: { label: '已就绪', badge: 'badge-success', icon: 'check' },
  pending: { label: '等待解析', badge: 'badge-warning', icon: 'clock' },
  parsing: { label: '解析中', badge: 'badge-soft', icon: 'refresh' },
  failed: { label: '解析失败', badge: 'badge-danger', icon: 'alert' },
}
const JOB_STATUS_LABELS: Record<string, string> = {
  queued: '排队中',
  running: '执行中',
  success: '成功',
  failed: '失败',
}
const JOB_STEP_LABELS: Record<string, string> = {
  queued: '任务排队',
  parse: '解析文件',
  chunk: '切分章节',
  index: '写入索引',
  done: '处理完成',
}

type DocTypeFilter = Lowercase<DocumentType> | ''
type SortOption = 'updated_at_desc' | 'created_at_desc' | 'title_asc'
type UploadStatus = 'waiting' | 'uploading' | 'success' | 'failed'
interface UploadQueueItem {
  id: number
  name: string
  size: number
  file: File
  status: UploadStatus
  error: string
}

const auth = useAuthStore()
const toasts = useToastStore()
const route = useRoute()
const router = useRouter()

const loading = ref(false)
const documents = ref<DocumentItem[]>([])
const total = ref(0)
const page = ref(1)
const knowledgeBaseId = ref<number | ''>(initialNumber('kb') ?? '')
const statusFilter = ref<DocumentStatus | ''>('')
const typeFilter = ref<DocTypeFilter>('')
const keyword = ref('')
const appliedKeyword = ref('')
const sort = ref<SortOption>('updated_at_desc')
const summary = ref<DocumentSummary>({ ...EMPTY_SUMMARY })

const kbOptions = ref<KnowledgeBase[]>([])
const managedKbs = ref<KnowledgeBase[]>([])
const kbsLoading = ref(false)

const uploadKbId = ref<number | ''>('')
const dragActive = ref(false)
const uploadQueue = ref<UploadQueueItem[]>([])
const fileInput = ref<HTMLInputElement | null>(null)
let uploadSeq = 0

const detailOpen = ref(false)
const detailLoading = ref(false)
const detail = ref<DocumentItem | null>(null)
const sections = ref<DocumentSection[]>([])
const sectionsLoading = ref(false)
const sectionsError = ref('')
const jobs = ref<ProcessingJob[]>([])
const jobsLoading = ref(false)
const actionPending = ref(false)

const editOpen = ref(false)
const editPending = ref(false)
const editForm = reactive({ title: '', source: '', version: '' })
const editError = ref('')

const replaceOpen = ref(false)
const replacePending = ref(false)
const replaceFile = ref<File | null>(null)
const replaceVersion = ref('')
const replaceError = ref('')
const replaceInput = ref<HTMLInputElement | null>(null)

const deleteOpen = ref(false)
const deletePending = ref(false)

const sectionOpen = ref(false)
const sectionLoading = ref(false)
const sectionData = ref<DocumentSection | null>(null)

const pageCount = computed(() => Math.max(1, Math.ceil(total.value / PAGE_SIZE)))
const manageableKbIds = computed(() => new Set(managedKbs.value.map((kb) => kb.id)))
const kbColorMap = computed(() => new Map(kbOptions.value.map((kb) => [kb.id, kb.color] as const)))
const metrics = computed(() => [
  {
    key: '' as const,
    label: '全部文档',
    value: summary.value.total,
    icon: 'file' as IconName,
    tone: 'muted',
  },
  {
    key: 'success' as const,
    label: '已就绪',
    value: summary.value.success,
    icon: 'check' as IconName,
    tone: 'success',
  },
  {
    key: 'pending' as const,
    label: '等待解析',
    value: summary.value.pending,
    icon: 'clock' as IconName,
    tone: 'warning',
  },
  {
    key: 'parsing' as const,
    label: '解析中',
    value: summary.value.parsing,
    icon: 'refresh' as IconName,
    tone: 'info',
  },
  {
    key: 'failed' as const,
    label: '解析失败',
    value: summary.value.failed,
    icon: 'alert' as IconName,
    tone: 'danger',
  },
])
const uploadBusy = computed(() =>
  uploadQueue.value.some((item) => item.status === 'waiting' || item.status === 'uploading'),
)
const uploadableKbs = computed(() => managedKbs.value)
const listBusy = computed(() =>
  documents.value.some(
    (doc) => doc.status === 'pending' || doc.status === 'parsing' || doc.is_updating,
  ),
)
const detailBusy = computed(
  () =>
    Boolean(detail.value) &&
    (detail.value?.status === 'pending' ||
      detail.value?.status === 'parsing' ||
      detail.value?.is_updating === true),
)
const hasBusy = computed(() => listBusy.value || (detailOpen.value && detailBusy.value))
const canManageDetail = computed(() => Boolean(detail.value && canManageDoc(detail.value)))
const docFromQuery = computed(() => {
  const raw = route.query.doc
  const value = Array.isArray(raw) ? raw[0] : raw
  const parsed = value ? Number(value) : null
  return parsed && Number.isFinite(parsed) ? parsed : null
})

let pollTimer: number | undefined

function initialNumber(key: string): number | null {
  const raw = route.query[key]
  const value = Array.isArray(raw) ? raw[0] : raw
  const parsed = value ? Number(value) : NaN
  return Number.isFinite(parsed) && parsed > 0 ? parsed : null
}

function parseDate(value: string | null | undefined): Date | null {
  if (!value) return null
  return new Date(/[zZ]$|[+-]\d\d:\d\d$/.test(value) ? value : `${value}Z`)
}

function formatTime(value: string | null | undefined): string {
  const date = parseDate(value)
  if (!date) return '—'
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date)
}

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

function statusMeta(status: DocumentStatus) {
  return STATUS_META[status] ?? STATUS_META.pending
}

function statusBadge(status: DocumentStatus): string {
  return statusMeta(status).badge
}

function jobStatusClass(status: string): string {
  if (status === 'success') return 'badge-success'
  if (status === 'failed') return 'badge-danger'
  if (status === 'running') return 'badge-soft'
  return 'badge-warning'
}

function jobStepLabel(step: string): string {
  return JOB_STEP_LABELS[step] ?? step
}

function canManageDoc(doc: DocumentItem): boolean {
  return auth.hasRole('global_admin') || manageableKbIds.value.has(doc.knowledge_base_id)
}

function kbColor(id: number): string {
  return kbColorMap.value.get(id) ?? '#64748B'
}

function validateUploadFile(file: File): string {
  const extension = file.name.split('.').pop()?.toLowerCase() ?? ''
  if (!ALLOWED_EXTENSIONS.includes(extension)) return '仅支持 PDF、DOCX、MD 文件'
  if (file.size === 0) return '不能上传空文件'
  if (file.size > MAX_UPLOAD_BYTES) return '文件超过 50MB 上限'
  return ''
}

function buildQuery() {
  return {
    page: page.value,
    page_size: PAGE_SIZE,
    knowledge_base_id: knowledgeBaseId.value || undefined,
    status: statusFilter.value,
    doc_type: typeFilter.value,
    q: appliedKeyword.value,
    sort: sort.value,
  }
}

async function loadDocuments(silent = false): Promise<void> {
  if (!silent) loading.value = true
  try {
    const data = await knowledgeApi.documents(buildQuery())
    documents.value = data.items
    total.value = data.total
    if (page.value > pageCount.value) {
      page.value = pageCount.value
      await loadDocuments(silent)
    }
  } catch (error) {
    if (!silent) toasts.error(errorMessage(error, '文档列表加载失败'))
  } finally {
    if (!silent) loading.value = false
  }
}

async function loadSummary(): Promise<void> {
  try {
    summary.value = await knowledgeApi.documentSummary(knowledgeBaseId.value || undefined)
  } catch {
    // 指标失败不阻塞列表。
  }
}

async function loadKnowledgeBases(): Promise<void> {
  kbsLoading.value = true
  try {
    const [accessible, managed] = await Promise.all([
      knowledgeApi.knowledgeBases({
        scope: 'accessible',
        status: 'active',
        page: 1,
        page_size: 100,
      }),
      knowledgeApi.knowledgeBases({
        scope: 'managed',
        status: 'active',
        page: 1,
        page_size: 100,
      }),
    ])
    kbOptions.value = accessible.items
    managedKbs.value = managed.items.filter((kb) => kb.can_manage)
    const current = managedKbs.value.find((kb) => kb.id === knowledgeBaseId.value)
    if (!uploadKbId.value) {
      uploadKbId.value = current?.id ?? managedKbs.value[0]?.id ?? ''
    }
  } catch (error) {
    toasts.error(errorMessage(error, '知识库选项加载失败'))
  } finally {
    kbsLoading.value = false
  }
}

async function refreshAll(): Promise<void> {
  await Promise.all([loadDocuments(), loadSummary()])
}

function applyFilters(): void {
  page.value = 1
  void refreshAll()
}

function applySearch(): void {
  appliedKeyword.value = keyword.value.trim()
  applyFilters()
}

function setStatus(status: DocumentStatus | ''): void {
  statusFilter.value = statusFilter.value === status ? '' : status
  page.value = 1
  void loadDocuments()
}

function onKbFilterChange(): void {
  page.value = 1
  const query = { ...route.query }
  if (knowledgeBaseId.value) query.kb = String(knowledgeBaseId.value)
  else delete query.kb
  delete query.doc
  void router.replace({ path: '/docs', query })
  void Promise.all([loadDocuments(), loadSummary()])
}

function resetFilters(): void {
  knowledgeBaseId.value = ''
  statusFilter.value = ''
  typeFilter.value = ''
  keyword.value = ''
  appliedKeyword.value = ''
  sort.value = 'updated_at_desc'
  page.value = 1
  const query = { ...route.query }
  delete query.kb
  delete query.doc
  void router.replace({ path: '/docs', query })
  void Promise.all([loadDocuments(), loadSummary()])
}

function changePage(next: number): void {
  if (next < 1 || next > pageCount.value || next === page.value) return
  page.value = next
  void loadDocuments()
}

async function loadSections(documentId: number, status?: DocumentStatus): Promise<void> {
  sections.value = []
  sectionsError.value = ''
  const currentStatus = status ?? detail.value?.status
  if (currentStatus === 'pending' || currentStatus === 'parsing') return
  if (currentStatus === 'failed') {
    sectionsError.value = '文档解析失败，暂无章节内容。'
    return
  }
  sectionsLoading.value = true
  try {
    const data = await knowledgeApi.sections(documentId, 1, 100)
    sections.value = data.items
    if (data.total > data.items.length) {
      sectionsError.value = `共 ${data.total} 个章节，当前仅展示前 ${data.items.length} 个。`
    }
  } catch (error) {
    sectionsError.value = errorMessage(error, '章节加载失败')
  } finally {
    sectionsLoading.value = false
  }
}

async function loadJobs(documentId: number): Promise<void> {
  jobsLoading.value = true
  try {
    const data = await knowledgeApi.jobs(documentId, 1, 20)
    jobs.value = data.items
  } catch {
    jobs.value = []
  } finally {
    jobsLoading.value = false
  }
}

async function openDocument(documentId: number, syncUrl = true): Promise<void> {
  if (!Number.isFinite(documentId) || documentId <= 0) return
  detailOpen.value = true
  detailLoading.value = true
  detail.value = null
  sections.value = []
  jobs.value = []
  sectionsError.value = ''
  if (syncUrl) {
    const query = { ...route.query, doc: String(documentId) }
    await router.replace({ path: '/docs', query })
  }
  try {
    const doc = await knowledgeApi.document(documentId)
    detail.value = doc
    detailLoading.value = false
    const tasks = [loadSections(documentId, doc.status)]
    if (canManageDoc(doc)) tasks.push(loadJobs(documentId))
    await Promise.all(tasks)
  } catch (error) {
    toasts.error(errorMessage(error, '文档详情加载失败'))
    closeDetail()
  } finally {
    detailLoading.value = false
  }
}

function closeDetail(syncUrl = true): void {
  detailOpen.value = false
  detail.value = null
  sections.value = []
  jobs.value = []
  sectionsError.value = ''
  if (syncUrl && docFromQuery.value !== null) {
    const query = { ...route.query }
    delete query.doc
    void router.replace({ path: '/docs', query })
  }
}

async function refreshDetail(): Promise<void> {
  if (!detail.value) return
  try {
    const doc = await knowledgeApi.document(detail.value.id)
    detail.value = doc
    await loadSections(doc.id, doc.status)
    if (canManageDoc(doc)) await loadJobs(doc.id)
  } catch {
    // 轮询失败静默处理。
  }
}

async function pollBusy(): Promise<void> {
  await Promise.all([loadDocuments(true), loadSummary()])
  if (detailOpen.value && detailBusy.value) await refreshDetail()
}

function startPolling(): void {
  if (pollTimer !== undefined) return
  pollTimer = window.setInterval(() => {
    void pollBusy()
  }, 5000)
}

function stopPolling(): void {
  if (pollTimer !== undefined) {
    window.clearInterval(pollTimer)
    pollTimer = undefined
  }
}

watch(hasBusy, (busy) => {
  if (busy) startPolling()
  else stopPolling()
})

watch(
  docFromQuery,
  (documentId) => {
    const differentDocument = detail.value !== null && detail.value.id !== documentId
    if (documentId && (!detailOpen.value || differentDocument)) {
      void openDocument(documentId, false)
    } else if (!documentId && detailOpen.value) {
      closeDetail(false)
    }
  },
  { immediate: true },
)

watch(
  () => route.query.kb,
  (raw) => {
    const value = Array.isArray(raw) ? raw[0] : raw
    const parsed = value ? Number(value) : null
    const next = parsed && Number.isFinite(parsed) && parsed > 0 ? parsed : ''
    if (next !== knowledgeBaseId.value) {
      knowledgeBaseId.value = next
      page.value = 1
      void Promise.all([loadDocuments(), loadSummary()])
    }
  },
)

function triggerUpload(): void {
  fileInput.value?.click()
}

function onFileChange(event: Event): void {
  const input = event.target as HTMLInputElement
  if (input.files && input.files.length) void handleFiles(Array.from(input.files))
  input.value = ''
}

function onDrop(event: DragEvent): void {
  dragActive.value = false
  if (event.dataTransfer?.files.length) {
    void handleFiles(Array.from(event.dataTransfer.files))
  }
}

async function handleFiles(files: File[]): Promise<void> {
  if (files.length === 0) return
  if (!uploadKbId.value) {
    toasts.error('请先在「上传到」中选择目标知识库')
    return
  }
  if (uploadBusy.value) {
    toasts.push('已有文件正在上传，请稍候')
    return
  }
  const entries: UploadQueueItem[] = files.map((file) => {
    const error = validateUploadFile(file)
    return {
      id: ++uploadSeq,
      name: file.name,
      size: file.size,
      file,
      status: error ? 'failed' : 'waiting',
      error,
    }
  })
  uploadQueue.value = [...entries, ...uploadQueue.value]
  const valid = entries.filter((entry) => entry.status === 'waiting')
  if (valid.length === 0) {
    toasts.error('所选文件均不符合上传要求')
    return
  }

  for (const entry of valid) {
    if (!uploadKbId.value) return
    const queued = uploadQueue.value.find((item) => item.id === entry.id)
    if (queued) queued.status = 'uploading'
    try {
      await knowledgeApi.uploadDocument(uploadKbId.value, entry.file, { version: 'v1.0' })
      if (queued) {
        queued.status = 'success'
        queued.error = ''
      }
      toasts.success(`「${entry.name}」已上传，正在解析`)
    } catch (error) {
      const message = errorMessage(error, '上传失败')
      if (queued) {
        queued.status = 'failed'
        queued.error = message
      }
      toasts.error(`${entry.name}：${message}`)
    }
  }
  await Promise.all([loadDocuments(true), loadSummary()])
}

function clearFinishedUploads(): void {
  uploadQueue.value = uploadQueue.value.filter((item) => item.status !== 'success')
}

function openEdit(): void {
  if (!detail.value) return
  editForm.title = detail.value.title
  editForm.source = detail.value.source
  editForm.version = detail.value.version
  editError.value = ''
  editOpen.value = true
}

async function submitEdit(): Promise<void> {
  if (!detail.value) return
  const title = editForm.title.trim()
  const version = editForm.version.trim()
  if (!title) {
    editError.value = '文档标题不能为空'
    return
  }
  if (!version) {
    editError.value = '版本号不能为空'
    return
  }
  editPending.value = true
  editError.value = ''
  try {
    const updated = await knowledgeApi.updateDocument(detail.value.id, {
      title,
      source: editForm.source.trim(),
      version,
    })
    detail.value = updated
    editOpen.value = false
    toasts.success('文档信息已更新')
    await Promise.all([loadDocuments(true), loadSummary()])
  } catch (error) {
    editError.value = errorMessage(error, '保存失败')
  } finally {
    editPending.value = false
  }
}

function openReplace(): void {
  replaceFile.value = null
  replaceVersion.value = ''
  replaceError.value = ''
  replaceOpen.value = true
}

function onReplaceFileChange(event: Event): void {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0] ?? null
  replaceError.value = ''
  if (!file) {
    replaceFile.value = null
    return
  }
  const error = validateUploadFile(file)
  if (error) {
    replaceError.value = error
    replaceFile.value = null
    input.value = ''
    return
  }
  replaceFile.value = file
}

async function submitReplace(): Promise<void> {
  if (!detail.value || !replaceFile.value) {
    replaceError.value = '请选择要替换的文件'
    return
  }
  replacePending.value = true
  replaceError.value = ''
  try {
    const updated = await knowledgeApi.replaceDocumentFile(
      detail.value.id,
      replaceFile.value,
      replaceVersion.value.trim() || undefined,
    )
    detail.value = updated
    sections.value = []
    jobs.value = []
    replaceOpen.value = false
    toasts.success('新版本已上传，正在重建索引')
    await Promise.all([loadDocuments(true), loadSummary()])
    if (canManageDoc(updated)) await loadJobs(updated.id)
  } catch (error) {
    replaceError.value = errorMessage(error, '替换文件失败')
  } finally {
    replacePending.value = false
  }
}

async function runAction(action: 'reindex' | 'retry'): Promise<void> {
  if (!detail.value) return
  actionPending.value = true
  try {
    const updated =
      action === 'reindex'
        ? await knowledgeApi.reindexDocument(detail.value.id)
        : await knowledgeApi.retryDocument(detail.value.id)
    detail.value = updated
    sections.value = []
    sectionsError.value = ''
    toasts.success(action === 'reindex' ? '已开始重新索引' : '已重新提交解析')
    await Promise.all([loadDocuments(true), loadSummary()])
    if (canManageDoc(updated)) await loadJobs(updated.id)
  } catch (error) {
    toasts.error(errorMessage(error, action === 'reindex' ? '重新索引失败' : '重试失败'))
  } finally {
    actionPending.value = false
  }
}

function openDelete(): void {
  deleteOpen.value = true
}

async function submitDelete(): Promise<void> {
  if (!detail.value) return
  deletePending.value = true
  try {
    await knowledgeApi.deleteDocument(detail.value.id)
    deleteOpen.value = false
    toasts.success('文档已永久删除')
    closeDetail()
    await Promise.all([loadDocuments(), loadSummary()])
  } catch (error) {
    toasts.error(errorMessage(error, '删除失败'))
  } finally {
    deletePending.value = false
  }
}

async function handleDownload(doc: DocumentItem): Promise<void> {
  try {
    await downloadDocument(doc.id, doc.title)
  } catch (error) {
    toasts.error(errorMessage(error, '下载失败'))
  }
}

async function openSection(section: DocumentSection): Promise<void> {
  if (!detail.value) return
  sectionOpen.value = true
  sectionLoading.value = true
  sectionData.value = null
  try {
    sectionData.value = await knowledgeApi.section(detail.value.id, section.id)
  } catch (error) {
    toasts.error(errorMessage(error, '章节内容加载失败'))
  } finally {
    sectionLoading.value = false
  }
}

onMounted(() => {
  void loadKnowledgeBases()
  void refreshAll()
})

onBeforeUnmount(() => {
  stopPolling()
})
</script>

<template>
  <div class="page-stack">
    <div class="metric-grid doc-metric-grid">
      <button
        v-for="item in metrics"
        :key="item.key"
        type="button"
        :class="[
          'metric-card',
          'metric-button',
          item.tone,
          { selected: statusFilter === item.key },
        ]"
        @click="setStatus(item.key)"
      >
        <span class="metric-icon"><AppIcon :name="item.icon" :size="18" /></span>
        <span class="metric-main">
          <strong>{{ item.value }}</strong>
          <span>{{ item.label }}</span>
        </span>
        <AppIcon v-if="statusFilter === item.key" name="check" :size="14" class="metric-check" />
      </button>
    </div>

    <div
      :class="['doc-dropzone', { active: dragActive, disabled: uploadableKbs.length === 0 }]"
      @dragenter.prevent="dragActive = true"
      @dragover.prevent="dragActive = true"
      @dragleave.prevent="dragActive = false"
      @drop.prevent="onDrop"
    >
      <span class="doc-dropzone-icon"><AppIcon name="upload" :size="22" /></span>
      <div class="doc-dropzone-main">
        <strong>
          {{ dragActive ? '松开即可上传' : '拖拽文件到这里，或选择文件上传' }}
        </strong>
        <span> 支持 PDF / DOCX / MD · 单文件 ≤ 50MB · ≤ 300 页 · 可一次选择多个文件 </span>
        <span
          v-if="!kbsLoading && uploadableKbs.length === 0"
          class="doc-dropzone-hint danger-text"
        >
          暂无管理中的知识库，无法上传。请先创建知识库或联系管理员授权。
        </span>
      </div>
      <div class="doc-dropzone-actions">
        <label class="upload-kb-field">
          <span>上传到</span>
          <select
            v-model="uploadKbId"
            class="select-sm"
            :disabled="uploadableKbs.length === 0 || uploadBusy"
          >
            <option v-if="uploadableKbs.length === 0" value="">暂无可用知识库</option>
            <option v-for="kb in uploadableKbs" :key="kb.id" :value="kb.id">
              {{ kb.name }}
            </option>
          </select>
        </label>
        <button
          type="button"
          class="btn btn-primary btn-sm"
          :disabled="uploadableKbs.length === 0 || uploadBusy"
          @click="triggerUpload"
        >
          <AppIcon name="upload" :size="15" />
          {{ uploadBusy ? '上传中…' : '选择文件' }}
        </button>
        <input
          ref="fileInput"
          type="file"
          class="visually-hidden"
          accept=".pdf,.docx,.md"
          multiple
          @change="onFileChange"
        />
      </div>
    </div>

    <div v-if="uploadQueue.length" class="card upload-queue">
      <div class="upload-queue-head">
        <strong>上传队列</strong>
        <button type="button" class="text-btn" @click="clearFinishedUploads">清除已完成</button>
      </div>
      <div v-for="item in uploadQueue" :key="item.id" :class="['upload-queue-row', item.status]">
        <span class="upload-file-icon"><AppIcon name="file" :size="15" /></span>
        <div class="upload-file-main">
          <strong>{{ item.name }}</strong>
          <span>
            {{ formatSize(item.size) }}
            <template v-if="item.error"> · {{ item.error }}</template>
          </span>
        </div>
        <span
          :class="[
            'badge',
            item.status === 'success'
              ? 'badge-success'
              : item.status === 'failed'
                ? 'badge-danger'
                : item.status === 'uploading'
                  ? 'badge-soft'
                  : 'badge-warning',
          ]"
        >
          {{
            item.status === 'success'
              ? '上传成功'
              : item.status === 'failed'
                ? '失败'
                : item.status === 'uploading'
                  ? '上传中'
                  : '等待中'
          }}
        </span>
      </div>
    </div>

    <div class="card toolbar">
      <div class="toolbar-left doc-filters">
        <select v-model="knowledgeBaseId" class="select-sm" @change="onKbFilterChange">
          <option value="">全部知识库</option>
          <option v-for="kb in kbOptions" :key="kb.id" :value="kb.id">{{ kb.name }}</option>
        </select>
        <select v-model="statusFilter" class="select-sm" @change="applyFilters">
          <option value="">全部状态</option>
          <option value="success">已就绪</option>
          <option value="pending">等待解析</option>
          <option value="parsing">解析中</option>
          <option value="failed">解析失败</option>
        </select>
        <select v-model="typeFilter" class="select-sm" @change="applyFilters">
          <option value="">全部类型</option>
          <option value="pdf">PDF</option>
          <option value="docx">DOCX</option>
          <option value="md">Markdown</option>
        </select>
        <select v-model="sort" class="select-sm" @change="applyFilters">
          <option value="updated_at_desc">最近更新</option>
          <option value="created_at_desc">最近上传</option>
          <option value="title_asc">标题排序</option>
        </select>
      </div>
      <div class="toolbar-right">
        <label class="search-shell">
          <AppIcon name="search" :size="15" />
          <input
            v-model="keyword"
            type="search"
            placeholder="搜索文档标题、来源…"
            @keyup.enter="applySearch"
          />
        </label>
        <button type="button" class="btn btn-ghost btn-sm" @click="applySearch">搜索</button>
        <button
          v-if="appliedKeyword || statusFilter || typeFilter || knowledgeBaseId"
          type="button"
          class="text-btn"
          @click="resetFilters"
        >
          重置
        </button>
        <button type="button" class="icon-btn" title="刷新" @click="refreshAll">
          <AppIcon name="refresh" :size="16" />
        </button>
      </div>
    </div>

    <div class="card table-card">
      <div class="table-scroll">
        <table>
          <thead>
            <tr>
              <th>文档</th>
              <th>知识库</th>
              <th>类型</th>
              <th>状态</th>
              <th>负责人</th>
              <th>更新时间</th>
              <th class="right">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading">
              <td colspan="7">
                <div class="table-loading">
                  <span class="spinner" aria-hidden="true" />
                  正在加载文档…
                </div>
              </td>
            </tr>
            <tr v-else-if="documents.length === 0">
              <td colspan="7">
                <EmptyState
                  compact
                  icon="file"
                  :title="
                    appliedKeyword || statusFilter || typeFilter || knowledgeBaseId
                      ? '没有匹配的文档'
                      : '暂无文档'
                  "
                  :description="
                    appliedKeyword || statusFilter || typeFilter || knowledgeBaseId
                      ? '调整筛选条件后再试。'
                      : '拖拽或选择 PDF、DOCX、MD 文件上传，解析完成后即可用于知识问答。'
                  "
                />
              </td>
            </tr>
            <template v-else>
              <tr
                v-for="doc in documents"
                :key="doc.id"
                class="clickable-row"
                @click="openDocument(doc.id)"
              >
                <td>
                  <div class="doc-title-cell">
                    <span :class="['doc-file-icon', doc.doc_type.toLowerCase()]">
                      <AppIcon name="file" :size="16" />
                    </span>
                    <div>
                      <strong>{{ doc.title }}</strong>
                      <span class="micro-text">
                        {{ doc.source || '未标注来源' }} · {{ doc.version }} ·
                        {{ formatSize(doc.size_bytes) }}
                      </span>
                    </div>
                  </div>
                </td>
                <td>
                  <span class="doc-kb-cell">
                    <span class="kb-dot" :style="{ background: kbColor(doc.knowledge_base_id) }" />
                    {{ doc.knowledge_base_name }}
                  </span>
                </td>
                <td>
                  <span :class="['doc-type-badge', doc.doc_type.toLowerCase()]">
                    {{ doc.doc_type }}
                  </span>
                </td>
                <td>
                  <div class="doc-status-cell">
                    <span :class="['badge', statusBadge(doc.status)]">
                      <AppIcon
                        v-if="doc.status === 'parsing'"
                        name="refresh"
                        :size="11"
                        class="spin"
                      />
                      {{ doc.status_label }}
                    </span>
                    <span v-if="doc.is_updating" class="mini-tag soft">更新索引中</span>
                    <span v-if="doc.status === 'failed'" class="micro-text danger-text">
                      {{ doc.error_message || '解析失败' }}
                    </span>
                  </div>
                </td>
                <td>
                  <span class="person-cell">
                    <UserAvatar
                      :name="doc.owner_name"
                      :avatar-key="doc.owner_avatar_key"
                      size="xs"
                    />
                    {{ doc.owner_name }}
                  </span>
                </td>
                <td>{{ formatTime(doc.updated_at) }}</td>
                <td class="right">
                  <div class="inline-actions end" @click.stop>
                    <button type="button" class="text-btn" @click="openDocument(doc.id)">
                      详情
                    </button>
                    <button
                      type="button"
                      class="icon-btn tiny"
                      title="下载原文件"
                      @click="handleDownload(doc)"
                    >
                      <AppIcon name="download" :size="15" />
                    </button>
                  </div>
                </td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>
      <div v-if="total > PAGE_SIZE" class="table-foot">
        <span>共 {{ total }} 篇文档</span>
        <div class="pager">
          <button
            type="button"
            class="pager-btn"
            :disabled="page <= 1"
            @click="changePage(page - 1)"
          >
            <AppIcon name="chevronRight" :size="14" class="flip-x" />
            上一页
          </button>
          <span class="pager-current">{{ page }} / {{ pageCount }}</span>
          <button
            type="button"
            class="pager-btn"
            :disabled="page >= pageCount"
            @click="changePage(page + 1)"
          >
            下一页
            <AppIcon name="chevronRight" :size="14" />
          </button>
        </div>
      </div>
    </div>

    <AppDrawer
      :open="detailOpen"
      :title="detail?.title ?? '文档详情'"
      :subtitle="detail ? `${detail.knowledge_base_name} · ${detail.version}` : '正在加载…'"
      wide
      @close="closeDetail()"
    >
      <div v-if="detailLoading" class="table-loading">
        <span class="spinner" aria-hidden="true" />
        正在加载文档详情…
      </div>
      <div v-else-if="detail" class="page-stack">
        <div class="doc-detail-hero">
          <span :class="['doc-file-icon', 'large', detail.doc_type.toLowerCase()]">
            <AppIcon name="file" :size="22" />
          </span>
          <div class="doc-detail-title">
            <div>
              <strong>{{ detail.title }}</strong>
              <span :class="['badge', statusBadge(detail.status)]">
                {{ detail.status_label }}
              </span>
              <span v-if="detail.is_updating" class="mini-tag soft">更新索引中</span>
            </div>
            <p class="micro-text">
              <span class="kb-dot" :style="{ background: kbColor(detail.knowledge_base_id) }" />
              {{ detail.knowledge_base_name }} · {{ detail.doc_type }} ·
              {{ formatSize(detail.size_bytes) }}
              <template v-if="detail.page_count"> · {{ detail.page_count }} 页</template>
            </p>
          </div>
        </div>

        <div v-if="detail.status === 'failed'" class="notice-banner danger">
          <AppIcon name="alert" :size="16" />
          <div>
            <strong>解析失败</strong>
            <span>{{ detail.error_message || '文件处理发生错误，可尝试重试。' }}</span>
          </div>
          <button
            v-if="canManageDetail"
            type="button"
            class="btn btn-secondary btn-sm"
            :disabled="actionPending"
            @click="runAction('retry')"
          >
            <AppIcon name="refresh" :size="14" />
            重试
          </button>
        </div>

        <div v-if="canManageDetail" class="doc-action-bar">
          <button type="button" class="btn btn-secondary btn-sm" @click="openEdit">
            <AppIcon name="edit" :size="14" />
            编辑信息
          </button>
          <button type="button" class="btn btn-secondary btn-sm" @click="openReplace">
            <AppIcon name="upload" :size="14" />
            替换文件
          </button>
          <button
            v-if="detail.status === 'success' || detail.status === 'failed'"
            type="button"
            class="btn btn-secondary btn-sm"
            :disabled="actionPending || detail.is_updating"
            @click="runAction('reindex')"
          >
            <AppIcon name="refresh" :size="14" />
            重新索引
          </button>
          <button type="button" class="btn btn-ghost btn-sm" @click="handleDownload(detail)">
            <AppIcon name="download" :size="14" />
            下载
          </button>
          <button type="button" class="btn btn-ghost btn-sm danger-text" @click="openDelete">
            <AppIcon name="trash" :size="14" />
            删除
          </button>
        </div>
        <div v-else class="doc-action-bar">
          <span class="readonly-pill">只读访问</span>
          <button type="button" class="btn btn-ghost btn-sm" @click="handleDownload(detail)">
            <AppIcon name="download" :size="14" />
            下载
          </button>
        </div>

        <div class="detail-meta-grid">
          <div>
            <span>负责人</span><strong>{{ detail.owner_name }}</strong>
          </div>
          <div>
            <span>创建人</span><strong>{{ detail.created_by_name }}</strong>
          </div>
          <div>
            <span>来源</span><strong>{{ detail.source || '—' }}</strong>
          </div>
          <div>
            <span>版本</span><strong>{{ detail.version }}</strong>
          </div>
          <div>
            <span>上传时间</span><strong>{{ formatTime(detail.created_at) }}</strong>
          </div>
          <div>
            <span>索引完成</span><strong>{{ formatTime(detail.indexed_at) }}</strong>
          </div>
        </div>

        <div class="section-head">
          <div>
            <p class="eyebrow">Sections</p>
            <h3>章节内容</h3>
          </div>
          <span class="micro-text">{{ sections.length }} 个章节</span>
        </div>
        <div v-if="sectionsLoading" class="table-loading">
          <span class="spinner" aria-hidden="true" />
          正在加载章节…
        </div>
        <div v-else-if="sections.length" class="doc-section-list">
          <button
            v-for="section in sections"
            :key="section.id"
            type="button"
            class="doc-section-row"
            @click="openSection(section)"
          >
            <span class="doc-section-index">{{ section.order_index }}</span>
            <span class="doc-section-main">
              <strong>{{ section.title }}</strong>
              <span class="micro-text">
                <template v-if="section.page_from">
                  第 {{ section.page_from }}
                  <template v-if="section.page_to && section.page_to !== section.page_from">
                    –{{ section.page_to }}
                  </template>
                  页
                </template>
                <template v-else>Markdown 章节</template>
              </span>
            </span>
            <AppIcon name="chevronRight" :size="15" />
          </button>
        </div>
        <p v-else-if="sectionsError" class="micro-text">{{ sectionsError }}</p>
        <EmptyState
          v-else
          compact
          icon="book"
          title="暂无章节"
          description="解析完成后，这里会显示可检索的章节内容。"
        />

        <template v-if="canManageDetail">
          <div class="section-head">
            <div>
              <p class="eyebrow">Jobs</p>
              <h3>处理任务</h3>
            </div>
            <span class="micro-text">{{ jobs.length }} 条记录</span>
          </div>
          <div v-if="jobsLoading" class="table-loading">
            <span class="spinner" aria-hidden="true" />
            正在加载任务记录…
          </div>
          <div v-else-if="jobs.length" class="doc-job-list">
            <div v-for="job in jobs" :key="job.id" class="doc-job-row">
              <span :class="['badge', jobStatusClass(job.status)]">
                {{ JOB_STATUS_LABELS[job.status] ?? job.status }}
              </span>
              <div class="doc-job-main">
                <strong>#{{ job.id }} · {{ jobStepLabel(job.step) }}</strong>
                <span class="micro-text">
                  第 {{ job.attempt }} 次尝试 · 创建 {{ formatTime(job.created_at) }}
                  <template v-if="job.finished_at">
                    · 完成 {{ formatTime(job.finished_at) }}</template
                  >
                </span>
                <span v-if="job.error" class="micro-text danger-text">{{ job.error }}</span>
              </div>
            </div>
          </div>
          <p v-else class="micro-text">暂无处理任务记录。</p>
        </template>
      </div>
      <template #footer>
        <button type="button" class="btn btn-ghost" @click="closeDetail()">关闭</button>
        <button
          v-if="detail"
          type="button"
          class="btn btn-secondary"
          @click="handleDownload(detail)"
        >
          <AppIcon name="download" :size="15" />
          下载原文件
        </button>
      </template>
    </AppDrawer>

    <AppDialog
      :open="editOpen"
      title="编辑文档信息"
      subtitle="仅修改元数据，不会触发重新解析"
      @close="editOpen = false"
    >
      <form class="form-stack" @submit.prevent="submitEdit">
        <label class="field">
          <span>文档标题</span>
          <input v-model="editForm.title" maxlength="255" />
        </label>
        <div class="form-grid-2">
          <label class="field">
            <span>来源</span>
            <input v-model="editForm.source" maxlength="255" placeholder="例如：产品部" />
          </label>
          <label class="field">
            <span>版本</span>
            <input v-model="editForm.version" maxlength="32" placeholder="v1.0" />
          </label>
        </div>
        <p v-if="editError" class="form-error">{{ editError }}</p>
      </form>
      <template #footer>
        <button type="button" class="btn btn-ghost" @click="editOpen = false">取消</button>
        <button type="button" class="btn btn-primary" :disabled="editPending" @click="submitEdit">
          {{ editPending ? '保存中…' : '保存修改' }}
        </button>
      </template>
    </AppDialog>

    <AppDialog
      :open="replaceOpen"
      title="替换文档文件"
      subtitle="替换后将重新解析并重建索引，处理期间文档不可检索"
      @close="replaceOpen = false"
    >
      <div class="form-stack">
        <button type="button" class="replace-file-picker" @click="replaceInput?.click()">
          <AppIcon name="upload" :size="20" />
          <span v-if="replaceFile">
            <strong>{{ replaceFile.name }}</strong>
            <span class="micro-text">{{ formatSize(replaceFile.size) }}</span>
          </span>
          <span v-else>
            <strong>选择替换文件</strong>
            <span class="micro-text">支持 PDF / DOCX / MD · ≤ 50MB</span>
          </span>
        </button>
        <input
          ref="replaceInput"
          type="file"
          class="visually-hidden"
          accept=".pdf,.docx,.md"
          @change="onReplaceFileChange"
        />
        <label class="field">
          <span>新版本号（可选）</span>
          <input v-model="replaceVersion" maxlength="32" placeholder="留空则自动递增版本号" />
        </label>
        <p v-if="replaceError" class="form-error">{{ replaceError }}</p>
      </div>
      <template #footer>
        <button type="button" class="btn btn-ghost" @click="replaceOpen = false">取消</button>
        <button
          type="button"
          class="btn btn-primary"
          :disabled="replacePending || !replaceFile"
          @click="submitReplace"
        >
          {{ replacePending ? '上传中…' : '替换并重建索引' }}
        </button>
      </template>
    </AppDialog>

    <AppDialog
      :open="deleteOpen"
      title="永久删除文档"
      subtitle="该操作不可撤销"
      @close="deleteOpen = false"
    >
      <div v-if="detail" class="form-stack">
        <div class="notice-banner danger">
          <AppIcon name="alert" :size="16" />
          <div>
            <strong>「{{ detail.title }}」</strong>
            <span> 文档、章节、切片与处理任务将永久删除；历史回答中的引用快照仍会保留。 </span>
          </div>
        </div>
      </div>
      <template #footer>
        <button type="button" class="btn btn-ghost" @click="deleteOpen = false">取消</button>
        <button
          type="button"
          class="btn btn-danger"
          :disabled="deletePending"
          @click="submitDelete"
        >
          {{ deletePending ? '删除中…' : '确认永久删除' }}
        </button>
      </template>
    </AppDialog>

    <AppDialog
      :open="sectionOpen"
      :title="sectionData?.title ?? '章节内容'"
      :subtitle="
        sectionData?.page_from
          ? `第 ${sectionData.page_from}${sectionData.page_to && sectionData.page_to !== sectionData.page_from ? `–${sectionData.page_to}` : ''} 页`
          : '章节正文'
      "
      @close="sectionOpen = false"
    >
      <div v-if="sectionLoading" class="table-loading">
        <span class="spinner" aria-hidden="true" />
        正在加载章节…
      </div>
      <pre v-else class="doc-section-content">{{ sectionData?.content || '（空章节）' }}</pre>
      <template #footer>
        <button type="button" class="btn btn-ghost" @click="sectionOpen = false">关闭</button>
      </template>
    </AppDialog>
  </div>
</template>
