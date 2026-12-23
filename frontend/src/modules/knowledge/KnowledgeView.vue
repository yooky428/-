<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { errorMessage } from '@/api'
import { knowledgeApi } from '@/api/knowledge'
import AppDialog from '@/components/ui/AppDialog.vue'
import AppDrawer from '@/components/ui/AppDrawer.vue'
import AppIcon from '@/components/ui/AppIcon.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import UserAvatar from '@/components/ui/UserAvatar.vue'
import { useToastStore } from '@/stores/toasts'
import type {
  KnowledgeBase,
  KnowledgeBaseMember,
  KnowledgeBaseScope,
  MemberCandidate,
} from '@/types/knowledge'

const PAGE_SIZE = 12
const COLORS = [
  { value: '#2563EB', label: '品牌蓝' },
  { value: '#0F766E', label: '青绿' },
  { value: '#B45309', label: '琥珀' },
  { value: '#7C3AED', label: '紫罗兰' },
  { value: '#DB2777', label: '玫红' },
  { value: '#475569', label: '石板灰' },
]
const ROLE_LABELS: Record<string, string> = {
  global_admin: '全局管理员',
  kb_admin: '知识库管理员',
  agent: '客服',
  user: '普通用户',
}

const route = useRoute()
const router = useRouter()
const toasts = useToastStore()

const scope = ref<KnowledgeBaseScope>('managed')
const loading = ref(false)
const items = ref<KnowledgeBase[]>([])
const total = ref(0)
const page = ref(1)
const keyword = ref('')
const appliedKeyword = ref('')
const metrics = ref({ total: 0, documents: 0, members: 0, manageable: 0 })

const createOpen = ref(false)
const createPending = ref(false)
const createForm = reactive({ name: '', description: '', color: COLORS[0]?.value ?? '#2563EB' })
const createError = ref('')

const editOpen = ref(false)
const editPending = ref(false)
const editTarget = ref<KnowledgeBase | null>(null)
const editForm = reactive({ name: '', description: '', color: '#2563EB' })
const editError = ref('')

const recycleOpen = ref(false)
const recyclePending = ref(false)
const recycleTarget = ref<KnowledgeBase | null>(null)
const recycleForm = reactive({ confirm_name: '', reason: '' })
const recycleError = ref('')

const detailOpen = ref(false)
const detailLoading = ref(false)
const detail = ref<KnowledgeBase | null>(null)
const members = ref<KnowledgeBaseMember[]>([])
const membersLoading = ref(false)
const memberKeyword = ref('')
const memberPending = ref(false)

const addMemberOpen = ref(false)
const candidates = ref<MemberCandidate[]>([])
const candidatesLoading = ref(false)
const candidateKeyword = ref('')
const selectedCandidateId = ref<number | ''>('')
const selectedIsAdmin = ref(false)

const pageCount = computed(() => Math.max(1, Math.ceil(total.value / PAGE_SIZE)))
const canManageDetail = computed(() => Boolean(detail.value?.can_manage))
const filteredMembers = computed(() => {
  const term = memberKeyword.value.trim().toLowerCase()
  if (!term) return members.value
  return members.value.filter(
    (member) =>
      member.name.toLowerCase().includes(term) || member.email.toLowerCase().includes(term),
  )
})
const filteredCandidates = computed(() => {
  const term = candidateKeyword.value.trim().toLowerCase()
  if (!term) return candidates.value
  return candidates.value.filter(
    (candidate) =>
      candidate.name.toLowerCase().includes(term) || candidate.email.toLowerCase().includes(term),
  )
})
const selectedCandidate = computed(
  () => candidates.value.find((item) => item.id === selectedCandidateId.value) ?? null,
)
const canMakeAdmin = computed(() => Boolean(selectedCandidate.value?.roles.includes('kb_admin')))
const kbFromQuery = computed(() => {
  const raw = route.query.kb
  const value = Array.isArray(raw) ? raw[0] : raw
  const parsed = value ? Number(value) : null
  return parsed && Number.isFinite(parsed) ? parsed : null
})

function formatDate(value: string | null | undefined): string {
  if (!value) return '—'
  const date = new Date(/[zZ]$|[+-]\d\d:\d\d$/.test(value) ? value : `${value}Z`)
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(date)
}

function formatTime(value: string | null | undefined): string {
  if (!value) return '—'
  const date = new Date(/[zZ]$|[+-]\d\d:\d\d$/.test(value) ? value : `${value}Z`)
  return new Intl.DateTimeFormat('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date)
}

function roleLabel(role: string): string {
  return ROLE_LABELS[role] ?? role
}

function resetCreate(): void {
  createForm.name = ''
  createForm.description = ''
  createForm.color = COLORS[0]?.value ?? '#2563EB'
  createError.value = ''
}

async function loadList(): Promise<void> {
  loading.value = true
  try {
    const data = await knowledgeApi.knowledgeBases({
      scope: scope.value,
      status: 'active',
      q: appliedKeyword.value,
      page: page.value,
      page_size: PAGE_SIZE,
    })
    items.value = data.items
    total.value = data.total
    if (page.value > pageCount.value) {
      page.value = pageCount.value
      await loadList()
    }
  } catch (error) {
    toasts.error(errorMessage(error, '知识库列表加载失败'))
  } finally {
    loading.value = false
  }
}

async function loadMetrics(): Promise<void> {
  try {
    const data = await knowledgeApi.knowledgeBases({
      scope: scope.value,
      status: 'active',
      q: appliedKeyword.value,
      page: 1,
      page_size: 100,
    })
    metrics.value = {
      total: data.total,
      documents: data.items.reduce((sum, item) => sum + item.document_count, 0),
      members: data.items.reduce((sum, item) => sum + item.member_count, 0),
      manageable: data.items.filter((item) => item.can_manage).length,
    }
  } catch {
    metrics.value = { total: 0, documents: 0, members: 0, manageable: 0 }
  }
}

async function refreshAll(): Promise<void> {
  await Promise.all([loadList(), loadMetrics()])
}

function setScope(next: KnowledgeBaseScope): void {
  if (scope.value === next) return
  scope.value = next
  page.value = 1
  closeDetail(false)
  void refreshAll()
}

function applySearch(): void {
  appliedKeyword.value = keyword.value.trim()
  page.value = 1
  void refreshAll()
}

function resetSearch(): void {
  keyword.value = ''
  appliedKeyword.value = ''
  page.value = 1
  void refreshAll()
}

function changePage(next: number): void {
  if (next < 1 || next > pageCount.value || next === page.value) return
  page.value = next
  void loadList()
}

async function loadMembers(kbId: number): Promise<void> {
  membersLoading.value = true
  try {
    const data = await knowledgeApi.members(kbId)
    members.value = data.items
  } catch (error) {
    toasts.error(errorMessage(error, '成员列表加载失败'))
  } finally {
    membersLoading.value = false
  }
}

async function openDetail(kbId: number, syncUrl = true): Promise<void> {
  if (!Number.isFinite(kbId) || kbId <= 0) return
  detailOpen.value = true
  detailLoading.value = true
  detail.value = null
  members.value = []
  memberKeyword.value = ''
  addMemberOpen.value = false
  if (syncUrl && kbFromQuery.value !== kbId) {
    await router.replace({ path: '/knowledge', query: { kb: String(kbId) } })
  }
  try {
    detail.value = await knowledgeApi.knowledgeBase(kbId)
    if (detail.value.can_manage) await loadMembers(kbId)
  } catch (error) {
    toasts.error(errorMessage(error, '知识库详情加载失败'))
    closeDetail()
  } finally {
    detailLoading.value = false
  }
}

function closeDetail(syncUrl = true): void {
  detailOpen.value = false
  detail.value = null
  members.value = []
  addMemberOpen.value = false
  if (syncUrl && kbFromQuery.value !== null) {
    void router.replace({ path: '/knowledge' })
  }
}

async function reloadDetail(): Promise<void> {
  if (!detail.value) return
  const id = detail.value.id
  detail.value = await knowledgeApi.knowledgeBase(id)
  if (detail.value.can_manage) await loadMembers(id)
  await refreshAll()
}

function openCreate(): void {
  resetCreate()
  createOpen.value = true
}

async function submitCreate(): Promise<void> {
  const name = createForm.name.trim()
  if (!name) {
    createError.value = '请输入知识库名称'
    return
  }
  createPending.value = true
  createError.value = ''
  try {
    const created = await knowledgeApi.createKnowledgeBase({
      name,
      description: createForm.description.trim(),
      color: createForm.color,
    })
    createOpen.value = false
    toasts.success('知识库已创建')
    scope.value = 'managed'
    page.value = 1
    await refreshAll()
    await openDetail(created.id)
  } catch (error) {
    createError.value = errorMessage(error, '创建失败')
  } finally {
    createPending.value = false
  }
}

function openEdit(kb: KnowledgeBase): void {
  editTarget.value = kb
  editForm.name = kb.name
  editForm.description = kb.description
  editForm.color = kb.color
  editError.value = ''
  editOpen.value = true
}

async function submitEdit(): Promise<void> {
  if (!editTarget.value) return
  const name = editForm.name.trim()
  if (!name) {
    editError.value = '请输入知识库名称'
    return
  }
  editPending.value = true
  editError.value = ''
  try {
    const updated = await knowledgeApi.updateKnowledgeBase(editTarget.value.id, {
      name,
      description: editForm.description.trim(),
      color: editForm.color,
    })
    editOpen.value = false
    toasts.success('知识库已更新')
    await refreshAll()
    if (detail.value?.id === updated.id) await reloadDetail()
  } catch (error) {
    editError.value = errorMessage(error, '保存失败')
  } finally {
    editPending.value = false
  }
}

function openRecycle(kb: KnowledgeBase): void {
  recycleTarget.value = kb
  recycleForm.confirm_name = ''
  recycleForm.reason = ''
  recycleError.value = ''
  recycleOpen.value = true
}

async function submitRecycle(): Promise<void> {
  if (!recycleTarget.value) return
  if (recycleForm.confirm_name !== recycleTarget.value.name) {
    recycleError.value = '输入的名称与知识库名称不一致'
    return
  }
  recyclePending.value = true
  recycleError.value = ''
  try {
    await knowledgeApi.recycleKnowledgeBase(recycleTarget.value.id, {
      confirm_name: recycleForm.confirm_name,
      reason: recycleForm.reason.trim(),
    })
    recycleOpen.value = false
    toasts.success('知识库已移入回收站，30 天内可恢复')
    if (detail.value?.id === recycleTarget.value.id) closeDetail()
    await refreshAll()
  } catch (error) {
    recycleError.value = errorMessage(error, '删除失败')
  } finally {
    recyclePending.value = false
  }
}

async function openAddMember(): Promise<void> {
  if (!detail.value) return
  addMemberOpen.value = true
  selectedCandidateId.value = ''
  selectedIsAdmin.value = false
  candidateKeyword.value = ''
  candidatesLoading.value = true
  try {
    const data = await knowledgeApi.memberCandidates(detail.value.id, 1, 50)
    candidates.value = data.items
  } catch (error) {
    toasts.error(errorMessage(error, '候选账号加载失败'))
  } finally {
    candidatesLoading.value = false
  }
}

async function submitAddMember(): Promise<void> {
  if (!detail.value || selectedCandidateId.value === '') {
    toasts.push('请选择要添加的账号')
    return
  }
  memberPending.value = true
  try {
    await knowledgeApi.addMember(detail.value.id, {
      user_id: selectedCandidateId.value,
      is_admin: selectedIsAdmin.value && canMakeAdmin.value,
    })
    toasts.success('成员已添加')
    addMemberOpen.value = false
    await reloadDetail()
  } catch (error) {
    toasts.error(errorMessage(error, '添加成员失败'))
  } finally {
    memberPending.value = false
  }
}

async function toggleMemberAdmin(member: KnowledgeBaseMember): Promise<void> {
  if (!detail.value) return
  memberPending.value = true
  try {
    await knowledgeApi.updateMember(detail.value.id, member.user_id, !member.is_admin)
    toasts.success(member.is_admin ? '已取消知识库管理员' : '已设为知识库管理员')
    await reloadDetail()
  } catch (error) {
    toasts.error(errorMessage(error, '成员权限更新失败'))
  } finally {
    memberPending.value = false
  }
}

async function removeMember(member: KnowledgeBaseMember): Promise<void> {
  if (!detail.value) return
  if (!window.confirm(`确认将 ${member.name} 移出「${detail.value.name}」？`)) return
  memberPending.value = true
  try {
    await knowledgeApi.removeMember(detail.value.id, member.user_id)
    toasts.success('成员已移除')
    await reloadDetail()
  } catch (error) {
    toasts.error(errorMessage(error, '移除成员失败'))
  } finally {
    memberPending.value = false
  }
}

function viewDocuments(kb: KnowledgeBase): void {
  void router.push({ path: '/docs', query: { kb: String(kb.id) } })
}

watch(
  kbFromQuery,
  (kbId) => {
    const differentKb = detail.value !== null && detail.value.id !== kbId
    if (kbId && (!detailOpen.value || differentKb)) {
      void openDetail(kbId, false)
    } else if (!kbId && detailOpen.value) {
      closeDetail(false)
    }
  },
  { immediate: true },
)

onMounted(() => {
  void refreshAll()
})
</script>

<template>
  <div class="page-stack">
    <div class="metric-grid kb-metric-grid">
      <div class="metric-card muted">
        <span class="metric-icon"><AppIcon name="layers" :size="18" /></span>
        <span class="metric-main">
          <strong>{{ metrics.total }}</strong>
          <span>{{ scope === 'managed' ? '我管理的知识库' : '可访问知识库' }}</span>
        </span>
      </div>
      <div class="metric-card info">
        <span class="metric-icon"><AppIcon name="file" :size="18" /></span>
        <span class="metric-main">
          <strong>{{ metrics.documents }}</strong>
          <span>知识文档</span>
        </span>
      </div>
      <div class="metric-card success">
        <span class="metric-icon"><AppIcon name="users" :size="18" /></span>
        <span class="metric-main">
          <strong>{{ metrics.members }}</strong>
          <span>成员关系</span>
        </span>
      </div>
      <div class="metric-card warning">
        <span class="metric-icon"><AppIcon name="shield" :size="18" /></span>
        <span class="metric-main">
          <strong>{{ metrics.manageable }}</strong>
          <span>我可管理</span>
        </span>
      </div>
    </div>

    <div class="card toolbar kb-toolbar">
      <div class="segmented" role="tablist" aria-label="知识库范围">
        <button
          type="button"
          :class="{ active: scope === 'managed' }"
          role="tab"
          :aria-selected="scope === 'managed'"
          @click="setScope('managed')"
        >
          我管理的
        </button>
        <button
          type="button"
          :class="{ active: scope === 'accessible' }"
          role="tab"
          :aria-selected="scope === 'accessible'"
          @click="setScope('accessible')"
        >
          我参与的
        </button>
      </div>
      <div class="toolbar-right">
        <label class="search-shell">
          <AppIcon name="search" :size="15" />
          <input
            v-model="keyword"
            type="search"
            placeholder="搜索知识库名称或描述…"
            @keyup.enter="applySearch"
          />
        </label>
        <button type="button" class="btn btn-ghost btn-sm" @click="applySearch">搜索</button>
        <button v-if="appliedKeyword" type="button" class="text-btn" @click="resetSearch">
          清除
        </button>
        <button type="button" class="btn btn-primary btn-sm" @click="openCreate">
          <AppIcon name="plus" :size="15" />
          新建知识库
        </button>
      </div>
    </div>

    <div v-if="loading" class="card table-loading">
      <span class="spinner" aria-hidden="true" />
      正在加载知识库…
    </div>

    <div v-else-if="items.length" class="kb-grid">
      <article
        v-for="kb in items"
        :key="kb.id"
        class="kb-card"
        :style="{ '--kb-color': kb.color }"
        tabindex="0"
        role="button"
        @click="openDetail(kb.id)"
        @keydown.enter="openDetail(kb.id)"
      >
        <div class="kb-card-top">
          <span class="kb-color-block"><AppIcon name="layers" :size="18" /></span>
          <div class="kb-card-title">
            <strong>{{ kb.name }}</strong>
            <span>{{ kb.is_admin ? '知识库管理员' : '只读成员' }}</span>
          </div>
          <span v-if="!kb.can_manage" class="badge badge-soft">只读</span>
          <span v-else class="badge badge-success">可管理</span>
        </div>
        <p class="kb-card-desc">{{ kb.description || '暂无描述，可进入详情补充知识库用途。' }}</p>
        <div class="kb-card-stats">
          <span><AppIcon name="file" :size="14" />{{ kb.document_count }} 篇文档</span>
          <span><AppIcon name="users" :size="14" />{{ kb.member_count }} 位成员</span>
        </div>
        <div class="kb-card-foot">
          <span class="micro-text"
            >{{ kb.created_by_name }} · {{ formatDate(kb.updated_at) }} 更新</span
          >
          <div class="kb-card-actions" @click.stop>
            <button type="button" class="icon-btn sm" title="查看文档" @click="viewDocuments(kb)">
              <AppIcon name="file" :size="15" />
            </button>
            <button
              v-if="kb.can_manage"
              type="button"
              class="icon-btn sm"
              title="编辑知识库"
              @click="openEdit(kb)"
            >
              <AppIcon name="edit" :size="15" />
            </button>
            <button
              v-if="kb.can_manage"
              type="button"
              class="icon-btn sm danger-icon"
              title="移入回收站"
              @click="openRecycle(kb)"
            >
              <AppIcon name="trash" :size="15" />
            </button>
          </div>
        </div>
      </article>
    </div>

    <div v-else class="card">
      <EmptyState
        icon="layers"
        :title="appliedKeyword ? '没有匹配的知识库' : '暂无知识库'"
        :description="
          appliedKeyword
            ? '换个关键词再试，或清除当前搜索条件。'
            : scope === 'managed'
              ? '新建知识库后，可维护描述、成员、管理员与文档范围。'
              : '联系知识库管理员将你加入成员后，这里会显示可访问范围。'
        "
      >
        <button
          v-if="!appliedKeyword"
          type="button"
          class="btn btn-primary btn-sm"
          @click="openCreate"
        >
          <AppIcon name="plus" :size="15" />
          新建知识库
        </button>
      </EmptyState>
    </div>

    <div v-if="total > PAGE_SIZE" class="card table-foot">
      <span class="micro-text">共 {{ total }} 个知识库</span>
      <div class="pager">
        <button type="button" class="pager-btn" :disabled="page <= 1" @click="changePage(page - 1)">
          <AppIcon name="chevronRight" :size="14" class="flip-x" />
        </button>
        <span>{{ page }} / {{ pageCount }}</span>
        <button
          type="button"
          class="pager-btn"
          :disabled="page >= pageCount"
          @click="changePage(page + 1)"
        >
          <AppIcon name="chevronRight" :size="14" />
        </button>
      </div>
    </div>

    <AppDialog
      :open="createOpen"
      title="新建知识库"
      subtitle="知识库是权限的最小单位，创建后会自动成为其管理员"
      @close="createOpen = false"
    >
      <form class="form-stack" @submit.prevent="submitCreate">
        <label class="field">
          <span>名称</span>
          <input v-model="createForm.name" maxlength="120" placeholder="例如：产品使用手册" />
        </label>
        <label class="field">
          <span>描述</span>
          <textarea
            v-model="createForm.description"
            rows="3"
            maxlength="2000"
            placeholder="说明知识库收录的内容与适用范围"
          />
        </label>
        <div class="field">
          <span>主题色</span>
          <div class="color-swatches">
            <button
              v-for="color in COLORS"
              :key="color.value"
              type="button"
              :class="['color-swatch', { active: createForm.color === color.value }]"
              :style="{ background: color.value }"
              :title="color.label"
              :aria-label="color.label"
              @click="createForm.color = color.value"
            />
          </div>
        </div>
        <p v-if="createError" class="form-error">{{ createError }}</p>
      </form>
      <template #footer>
        <button type="button" class="btn btn-ghost" @click="createOpen = false">取消</button>
        <button
          type="button"
          class="btn btn-primary"
          :disabled="createPending"
          @click="submitCreate"
        >
          {{ createPending ? '创建中…' : '创建知识库' }}
        </button>
      </template>
    </AppDialog>

    <AppDialog
      :open="editOpen"
      title="编辑知识库"
      :subtitle="editTarget ? `#${editTarget.id} · ${editTarget.name}` : ''"
      @close="editOpen = false"
    >
      <form class="form-stack" @submit.prevent="submitEdit">
        <label class="field">
          <span>名称</span>
          <input v-model="editForm.name" maxlength="120" />
        </label>
        <label class="field">
          <span>描述</span>
          <textarea v-model="editForm.description" rows="3" maxlength="2000" />
        </label>
        <div class="field">
          <span>主题色</span>
          <div class="color-swatches">
            <button
              v-for="color in COLORS"
              :key="color.value"
              type="button"
              :class="['color-swatch', { active: editForm.color === color.value }]"
              :style="{ background: color.value }"
              :title="color.label"
              :aria-label="color.label"
              @click="editForm.color = color.value"
            />
          </div>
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
      :open="recycleOpen"
      title="移入回收站"
      subtitle="知识库将在回收站保留 30 天，期间可恢复"
      @close="recycleOpen = false"
    >
      <div v-if="recycleTarget" class="form-stack">
        <div class="notice-banner danger">
          <AppIcon name="alert" :size="16" />
          <div>
            <strong>删除后立即停止检索</strong>
            <span>成员关系、文档与引用快照会保留；30 天后由后台任务永久删除。</span>
          </div>
        </div>
        <p class="micro-text">
          请输入知识库名称
          <strong class="danger-text">{{ recycleTarget.name }}</strong>
          以确认操作。
        </p>
        <label class="field">
          <span>知识库名称</span>
          <input v-model="recycleForm.confirm_name" autocomplete="off" />
        </label>
        <label class="field">
          <span>删除原因（可选）</span>
          <input v-model="recycleForm.reason" maxlength="255" placeholder="便于审计追溯" />
        </label>
        <p v-if="recycleError" class="form-error">{{ recycleError }}</p>
      </div>
      <template #footer>
        <button type="button" class="btn btn-ghost" @click="recycleOpen = false">取消</button>
        <button
          type="button"
          class="btn btn-danger"
          :disabled="recyclePending || recycleForm.confirm_name !== recycleTarget?.name"
          @click="submitRecycle"
        >
          {{ recyclePending ? '删除中…' : '确认移入回收站' }}
        </button>
      </template>
    </AppDialog>

    <AppDrawer
      :open="detailOpen"
      :title="detail?.name ?? '知识库详情'"
      :subtitle="
        detail ? `${detail.member_count} 位成员 · ${detail.document_count} 篇文档` : '正在加载…'
      "
      wide
      @close="closeDetail()"
    >
      <div v-if="detailLoading" class="table-loading">
        <span class="spinner" aria-hidden="true" />
        正在加载详情…
      </div>
      <div v-else-if="detail" class="page-stack">
        <div class="kb-detail-hero" :style="{ '--kb-color': detail.color }">
          <span class="kb-color-block large"><AppIcon name="layers" :size="22" /></span>
          <div>
            <div class="kb-detail-title">
              <strong>{{ detail.name }}</strong>
              <span v-if="detail.can_manage" class="badge badge-success">可管理</span>
              <span v-else class="badge badge-soft">只读</span>
            </div>
            <p>{{ detail.description || '暂无描述。' }}</p>
          </div>
        </div>

        <div class="detail-meta-grid">
          <div>
            <span>创建人</span><strong>{{ detail.created_by_name }}</strong>
          </div>
          <div>
            <span>创建时间</span><strong>{{ formatDate(detail.created_at) }}</strong>
          </div>
          <div>
            <span>最近更新</span><strong>{{ formatTime(detail.updated_at) }}</strong>
          </div>
          <div>
            <span>成员 / 文档</span
            ><strong>{{ detail.member_count }} / {{ detail.document_count }}</strong>
          </div>
        </div>

        <template v-if="canManageDetail">
          <div class="section-head">
            <div>
              <p class="eyebrow">Members</p>
              <h3>成员与权限</h3>
            </div>
            <button
              type="button"
              class="btn btn-ghost btn-sm"
              @click="addMemberOpen ? (addMemberOpen = false) : openAddMember()"
            >
              <AppIcon :name="addMemberOpen ? 'close' : 'plus'" :size="14" />
              {{ addMemberOpen ? '收起' : '添加成员' }}
            </button>
          </div>

          <div v-if="addMemberOpen" class="member-add-panel">
            <label class="field">
              <span>搜索候选账号</span>
              <input v-model="candidateKeyword" placeholder="姓名或邮箱" />
            </label>
            <label class="field">
              <span>选择账号</span>
              <select v-model="selectedCandidateId">
                <option value="">请选择成员</option>
                <option
                  v-for="candidate in filteredCandidates"
                  :key="candidate.id"
                  :value="candidate.id"
                >
                  {{ candidate.name }} · {{ candidate.email }}
                </option>
              </select>
            </label>
            <p v-if="selectedCandidate" class="micro-text">
              全局角色：{{ selectedCandidate.roles.map(roleLabel).join('、') || '无' }}
            </p>
            <label class="switch-label">
              <input v-model="selectedIsAdmin" type="checkbox" :disabled="!canMakeAdmin" />
              <span>设为知识库管理员</span>
              <span v-if="selectedCandidate && !canMakeAdmin" class="micro-text muted-cell">
                目标账号需先拥有 kb_admin 角色
              </span>
            </label>
            <div class="inline-actions">
              <button
                type="button"
                class="btn btn-primary btn-sm"
                :disabled="memberPending || selectedCandidateId === ''"
                @click="submitAddMember"
              >
                添加成员
              </button>
              <button type="button" class="text-btn" @click="addMemberOpen = false">取消</button>
            </div>
            <p v-if="candidatesLoading" class="micro-text">正在加载候选账号…</p>
            <p v-else-if="filteredCandidates.length === 0" class="micro-text">
              没有可添加的账号，所有可用账号均已加入。
            </p>
          </div>

          <label class="search-shell">
            <AppIcon name="search" :size="15" />
            <input v-model="memberKeyword" type="search" placeholder="筛选成员姓名或邮箱…" />
          </label>

          <div v-if="membersLoading" class="table-loading">
            <span class="spinner" aria-hidden="true" />
            正在加载成员…
          </div>
          <div v-else class="member-list">
            <div v-for="member in filteredMembers" :key="member.user_id" class="member-row">
              <UserAvatar :name="member.name" :avatar-key="member.avatar_key" size="sm" />
              <div class="member-main">
                <strong>
                  {{ member.name }}
                  <span v-if="member.is_admin" class="mini-tag">知识库管理员</span>
                </strong>
                <span>{{ member.email }}</span>
                <span class="micro-text">{{
                  member.roles.map(roleLabel).join(' · ') || '无全局角色'
                }}</span>
              </div>
              <div v-if="canManageDetail" class="member-actions">
                <button
                  type="button"
                  class="text-btn"
                  :disabled="memberPending"
                  @click="toggleMemberAdmin(member)"
                >
                  {{ member.is_admin ? '取消管理员' : '设为管理员' }}
                </button>
                <button
                  type="button"
                  class="text-btn danger-text"
                  :disabled="memberPending"
                  @click="removeMember(member)"
                >
                  移除
                </button>
              </div>
            </div>
            <p v-if="filteredMembers.length === 0" class="micro-text">没有匹配的成员。</p>
          </div>
        </template>
        <p v-else class="micro-text">
          成员名单仅知识库管理员可见。当前知识库共 {{ detail.member_count }} 位成员。
        </p>
      </div>
      <template #footer>
        <button type="button" class="btn btn-ghost" @click="closeDetail()">关闭</button>
        <button v-if="detail" type="button" class="btn btn-primary" @click="viewDocuments(detail)">
          <AppIcon name="file" :size="15" />
          查看文档
        </button>
      </template>
    </AppDrawer>
  </div>
</template>
