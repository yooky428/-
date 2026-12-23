<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { errorMessage } from '@/api'
import { downloadHistory, workbenchApi, type HistoryListQuery } from '@/api/workbench'
import AppButton from '@/components/ui/AppButton.vue'
import AppDrawer from '@/components/ui/AppDrawer.vue'
import AppIcon from '@/components/ui/AppIcon.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import UserAvatar from '@/components/ui/UserAvatar.vue'
import { useAuthStore } from '@/stores/auth'
import { useToastStore } from '@/stores/toasts'
import type {
  FeedbackRating,
  HistoryDetail,
  HistoryItem,
  QaOutcome,
  TicketStatus,
} from '@/types/workbench'

const auth = useAuthStore()
const toasts = useToastStore()
const route = useRoute()
const router = useRouter()

const PAGE_SIZE = 20
const OUTCOME_META: Record<QaOutcome, { label: string; tone: string }> = {
  answer: { label: '有据回答', tone: 'success' },
  weak: { label: '弱证据', tone: 'warning' },
  refusal: { label: '无依据拒答', tone: 'danger' },
  escalated: { label: '已转人工', tone: 'info' },
}
const outcomeOptions = (Object.keys(OUTCOME_META) as QaOutcome[]).map((value) => ({
  value,
  ...OUTCOME_META[value],
}))
const TICKET_LABELS: Record<TicketStatus, string> = {
  pending: '待处理',
  replied: '已回复',
  closed: '已关闭',
  cancelled: '已取消',
}

const loading = ref(false)
const items = ref<HistoryItem[]>([])
const total = ref(0)
const page = ref(1)
const keyword = ref('')
const appliedKeyword = ref('')
const outcomeFilter = ref<QaOutcome | ''>('')
const rangePreset = ref<'' | '7' | '30'>('')
const scope = ref<'all' | 'mine'>('all')
const includeHidden = ref(false)
const exporting = ref(false)
const clearing = ref(false)
const pendingRunId = ref<number | null>(null)

const detailOpen = ref(false)
const detailLoading = ref(false)
const detail = ref<HistoryDetail | null>(null)
const feedbackReason = ref('')
const feedbackPanelOpen = ref(false)
const feedbackPending = ref(false)

const canReadAll = computed(() => auth.can('history_read_all'))
const pageCount = computed(() => Math.max(1, Math.ceil(total.value / PAGE_SIZE)))
const activeFilters = computed(
  () =>
    Boolean(outcomeFilter.value || rangePreset.value || appliedKeyword.value) ||
    (canReadAll.value && (scope.value === 'mine' || includeHidden.value)),
)
const runFromQuery = computed(() => {
  const raw = route.query.run
  const value = Array.isArray(raw) ? raw[0] : raw
  return value ? Number(value) : null
})

function isoDate(date: Date): string {
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60_000)
  return local.toISOString().slice(0, 10)
}

function dateRange(): { created_from?: string; created_to?: string } {
  if (!rangePreset.value) return {}
  const days = Number(rangePreset.value)
  const end = new Date()
  const start = new Date()
  start.setDate(start.getDate() - (days - 1))
  return { created_from: isoDate(start), created_to: isoDate(end) }
}

function formatTime(value: string): string {
  const date = new Date(/[zZ]$|[+-]\d\d:\d\d$/.test(value) ? value : `${value}Z`)
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date)
}

function outcomeLabel(outcome: QaOutcome): string {
  return OUTCOME_META[outcome]?.label ?? outcome
}

function outcomeTone(outcome: QaOutcome): string {
  return OUTCOME_META[outcome]?.tone ?? 'muted'
}

function buildQuery(): HistoryListQuery {
  return {
    page: page.value,
    page_size: PAGE_SIZE,
    q: appliedKeyword.value,
    outcome: outcomeFilter.value,
    ...dateRange(),
    user_id: canReadAll.value && scope.value === 'mine' ? auth.user?.id : undefined,
    include_hidden: canReadAll.value && includeHidden.value,
  }
}

async function loadHistory(): Promise<void> {
  loading.value = true
  try {
    const data = await workbenchApi.history(buildQuery())
    items.value = data.items
    total.value = data.total
    if (page.value > pageCount.value) {
      page.value = pageCount.value
      await loadHistory()
    }
  } catch (error) {
    toasts.error(errorMessage(error, '问答历史加载失败'))
  } finally {
    loading.value = false
  }
}

function applyFilters(): void {
  appliedKeyword.value = keyword.value.trim()
  page.value = 1
  void loadHistory()
}

function setOutcome(outcome: QaOutcome | ''): void {
  outcomeFilter.value = outcomeFilter.value === outcome ? '' : outcome
  page.value = 1
  void loadHistory()
}

function setRange(preset: '' | '7' | '30'): void {
  rangePreset.value = rangePreset.value === preset ? '' : preset
  page.value = 1
  void loadHistory()
}

function resetFilters(): void {
  keyword.value = ''
  appliedKeyword.value = ''
  outcomeFilter.value = ''
  rangePreset.value = ''
  scope.value = 'all'
  includeHidden.value = false
  page.value = 1
  void loadHistory()
}

function changePage(next: number): void {
  if (next < 1 || next > pageCount.value || next === page.value) return
  page.value = next
  void loadHistory()
}

function changeScope(next: 'all' | 'mine'): void {
  scope.value = next
  page.value = 1
  void loadHistory()
}

function toggleHidden(): void {
  page.value = 1
  void loadHistory()
}

async function copyAnswer(): Promise<void> {
  if (!detail.value) return
  try {
    await navigator.clipboard.writeText(detail.value.answer_text)
    toasts.success('已复制回答')
  } catch {
    toasts.error('复制失败，请手动选择文本')
  }
}

async function openRun(runId: number, syncUrl = true): Promise<void> {
  if (!Number.isFinite(runId) || runId <= 0) return
  detailOpen.value = true
  detail.value = null
  feedbackReason.value = ''
  feedbackPanelOpen.value = false
  if (syncUrl && runFromQuery.value !== runId) {
    await router.replace({ path: '/history', query: { run: String(runId) } })
  }
  detailLoading.value = true
  try {
    detail.value = await workbenchApi.historyDetail(runId)
    feedbackReason.value = detail.value.feedback?.reason ?? ''
  } catch (error) {
    toasts.error(errorMessage(error, '问答详情加载失败'))
    closeDetail()
  } finally {
    detailLoading.value = false
  }
}

function closeDetail(): void {
  detailOpen.value = false
  detail.value = null
  if (runFromQuery.value !== null) {
    void router.replace({ path: '/history' })
  }
}

function syncItemFeedback(runId: number, feedback: HistoryItem['feedback']): void {
  const item = items.value.find((entry) => entry.run_id === runId)
  if (item) item.feedback = feedback
}

async function applyFeedback(rating: FeedbackRating): Promise<void> {
  if (!detail.value) return
  feedbackPending.value = true
  try {
    if (detail.value.feedback?.rating === rating) {
      await workbenchApi.deleteFeedback(detail.value.run_id)
      detail.value.feedback = null
      syncItemFeedback(detail.value.run_id, null)
      feedbackPanelOpen.value = false
      feedbackReason.value = ''
      toasts.push('已撤销反馈')
      return
    }
    if (rating === 'down' && !feedbackPanelOpen.value) {
      feedbackPanelOpen.value = true
      return
    }
    const result = await workbenchApi.feedback(
      detail.value.run_id,
      rating,
      rating === 'down' ? feedbackReason.value.trim() : '',
    )
    detail.value.feedback = result
    syncItemFeedback(detail.value.run_id, result)
    feedbackPanelOpen.value = false
    toasts.success('反馈已记录')
  } catch (error) {
    toasts.error(errorMessage(error, '反馈提交失败'))
  } finally {
    feedbackPending.value = false
  }
}

async function removeRun(item: HistoryItem): Promise<void> {
  const label = item.hidden ? '隐藏记录' : '这条问答历史'
  if (!window.confirm(`确认删除${label}？删除后不可恢复。`)) return
  pendingRunId.value = item.run_id
  try {
    await workbenchApi.deleteHistory(item.run_id)
    if (detail.value?.run_id === item.run_id) closeDetail()
    toasts.success('记录已删除')
    await loadHistory()
  } catch (error) {
    toasts.error(errorMessage(error, '删除失败'))
  } finally {
    pendingRunId.value = null
  }
}

async function clearMine(): Promise<void> {
  if (!window.confirm('确认清空你的全部问答历史？记录将被隐藏，管理员仍可审计。')) return
  clearing.value = true
  try {
    const result = await workbenchApi.clearHistory()
    toasts.success(`已清空 ${result.hidden_count} 条记录`)
    closeDetail()
    await loadHistory()
  } catch (error) {
    toasts.error(errorMessage(error, '清空失败'))
  } finally {
    clearing.value = false
  }
}

async function exportMine(): Promise<void> {
  exporting.value = true
  try {
    await downloadHistory()
    toasts.success('导出已开始')
  } catch (error) {
    toasts.error(errorMessage(error, '导出失败'))
  } finally {
    exporting.value = false
  }
}

watch(
  runFromQuery,
  (runId) => {
    const differentRun = detail.value !== null && detail.value.run_id !== runId
    if (runId && (!detailOpen.value || differentRun)) {
      void openRun(runId, false)
    } else if (!runId && detailOpen.value) {
      closeDetail()
    }
  },
  { immediate: true },
)

onMounted(() => {
  void loadHistory()
})
</script>

<template>
  <div class="page-stack">
    <div class="card toolbar history-toolbar">
      <div class="filter-chips">
        <button
          type="button"
          :class="['filter-chip', { active: outcomeFilter === '' }]"
          @click="setOutcome('')"
        >
          全部
        </button>
        <button
          v-for="item in outcomeOptions"
          :key="item.value"
          type="button"
          :class="['filter-chip', { active: outcomeFilter === item.value }]"
          @click="setOutcome(item.value)"
        >
          {{ item.label }}
        </button>
      </div>
      <div class="toolbar-right">
        <div class="segmented">
          <button type="button" :class="{ active: rangePreset === '7' }" @click="setRange('7')">
            近 7 天
          </button>
          <button type="button" :class="{ active: rangePreset === '30' }" @click="setRange('30')">
            近 30 天
          </button>
        </div>
        <label class="search-shell">
          <AppIcon name="search" :size="15" />
          <input
            v-model="keyword"
            type="search"
            placeholder="搜索问题内容…"
            @keydown.enter.prevent="applyFilters"
          />
        </label>
        <button v-if="activeFilters" type="button" class="text-btn" @click="resetFilters">
          清除筛选
        </button>
      </div>
    </div>

    <div v-if="canReadAll" class="card scope-bar">
      <div class="scope-bar-left">
        <span class="scope-bar-label">数据范围</span>
        <div class="segmented">
          <button type="button" :class="{ active: scope === 'all' }" @click="changeScope('all')">
            全部用户
          </button>
          <button type="button" :class="{ active: scope === 'mine' }" @click="changeScope('mine')">
            仅我的记录
          </button>
        </div>
        <label class="switch-label">
          <input v-model="includeHidden" type="checkbox" @change="toggleHidden" />
          包含已隐藏记录
        </label>
      </div>
      <div class="scope-bar-right">
        <button type="button" class="text-btn" :disabled="exporting" @click="exportMine">
          <AppIcon name="download" :size="14" />
          {{ exporting ? '导出中…' : '导出我的历史' }}
        </button>
        <button type="button" class="text-btn danger-text" :disabled="clearing" @click="clearMine">
          <AppIcon name="trash" :size="14" />
          {{ clearing ? '清理中…' : '清空我的历史' }}
        </button>
      </div>
    </div>
    <div v-else class="history-mini-bar">
      <span>
        <AppIcon name="history" :size="14" />
        共 {{ total }} 条问答记录
      </span>
      <div>
        <button type="button" class="text-btn" :disabled="exporting" @click="exportMine">
          <AppIcon name="download" :size="14" />
          导出
        </button>
        <button type="button" class="text-btn danger-text" :disabled="clearing" @click="clearMine">
          <AppIcon name="trash" :size="14" />
          清空
        </button>
      </div>
    </div>

    <div class="card table-card">
      <div class="table-scroll">
        <table class="history-table">
          <thead>
            <tr>
              <th>问题</th>
              <th>回答类型</th>
              <th v-if="canReadAll">提问人</th>
              <th>反馈</th>
              <th>引用</th>
              <th>提问时间</th>
              <th class="right">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading">
              <td :colspan="canReadAll ? 7 : 6"><div class="table-loading">正在加载历史…</div></td>
            </tr>
            <tr v-else-if="!items.length">
              <td :colspan="canReadAll ? 7 : 6">
                <EmptyState
                  compact
                  icon="history"
                  title="暂无问答历史"
                  description="完成一次知识问答后，可在这里回看回答、引用与反馈。"
                />
              </td>
            </tr>
            <tr
              v-for="item in items"
              v-else
              :key="item.run_id"
              class="clickable-row"
              @click="openRun(item.run_id)"
            >
              <td>
                <div class="history-question">
                  <strong>{{ item.question }}</strong>
                  <span>{{ item.answer_preview }}</span>
                  <span v-if="item.hidden" class="hidden-pill">
                    <AppIcon name="eyeOff" :size="12" />
                    已隐藏
                  </span>
                </div>
              </td>
              <td>
                <span :class="['status-pill', `outcome-${outcomeTone(item.outcome)}`]">
                  {{ outcomeLabel(item.outcome) }}
                </span>
              </td>
              <td v-if="canReadAll">
                <div class="person-cell">
                  <UserAvatar :name="item.user.name" :avatar-key="item.user.avatar_key" size="xs" />
                  {{ item.user.name }}
                </div>
              </td>
              <td>
                <span v-if="item.feedback" :class="['feedback-pill', item.feedback.rating]">
                  <AppIcon
                    :name="item.feedback.rating === 'up' ? 'thumbUp' : 'thumbDown'"
                    :size="13"
                  />
                  {{ item.feedback.rating === 'up' ? '有帮助' : '没帮助' }}
                </span>
                <span v-else class="muted-cell">—</span>
              </td>
              <td>
                <span class="citation-count">
                  <AppIcon name="link" :size="13" />
                  {{ item.citation_count }}
                </span>
              </td>
              <td class="muted-cell">{{ formatTime(item.created_at) }}</td>
              <td class="right" @click.stop>
                <button type="button" class="text-btn" @click="openRun(item.run_id)">详情</button>
                <button
                  type="button"
                  class="icon-btn tiny danger-text"
                  title="删除记录"
                  :disabled="pendingRunId === item.run_id"
                  @click="removeRun(item)"
                >
                  <AppIcon name="trash" :size="14" />
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-if="total > 0" class="table-foot">
        <span>共 {{ total }} 条记录 · 第 {{ page }}/{{ pageCount }} 页</span>
        <div class="pager">
          <button
            type="button"
            class="pager-btn"
            :disabled="page <= 1"
            @click="changePage(page - 1)"
          >
            <AppIcon name="chevronsLeft" :size="14" />
            上一页
          </button>
          <button
            type="button"
            class="pager-btn"
            :disabled="page >= pageCount"
            @click="changePage(page + 1)"
          >
            下一页
            <AppIcon name="chevronsRight" :size="14" />
          </button>
        </div>
      </div>
    </div>

    <AppDrawer
      :open="detailOpen"
      :title="detail ? detail.question : '问答详情'"
      :subtitle="
        detail
          ? `${formatTime(detail.created_at)} · ${detail.user.name} · ${outcomeLabel(detail.outcome)}`
          : '正在加载…'
      "
      wide
      @close="closeDetail"
    >
      <div v-if="detailLoading && !detail" class="table-loading">正在加载问答详情…</div>
      <template v-else-if="detail">
        <div class="detail-grid">
          <section class="detail-block">
            <div class="block-head">
              <div>
                <p class="eyebrow">Question</p>
                <h3>用户问题</h3>
              </div>
              <span :class="['status-pill', `outcome-${outcomeTone(detail.outcome)}`]">
                {{ outcomeLabel(detail.outcome) }}
              </span>
            </div>
            <p class="detail-question">{{ detail.question }}</p>
            <div v-if="detail.clarification" class="clarification-box">
              <span>澄清补充</span>
              <p>{{ detail.clarification }}</p>
            </div>
            <div class="detail-meta-grid">
              <div>
                <span>提问人</span><strong>{{ detail.user.name }}</strong>
              </div>
              <div>
                <span>耗时</span
                ><strong>{{ detail.latency_ms ? `${detail.latency_ms} ms` : '—' }}</strong>
              </div>
              <div>
                <span>分类</span><strong>{{ detail.classification || '未分类' }}</strong>
              </div>
              <div>
                <span>引用</span><strong>{{ detail.citations.length }} 条</strong>
              </div>
              <div>
                <span>上下文问题</span><strong>{{ detail.context_question || '—' }}</strong>
              </div>
              <div>
                <span>状态</span><strong>{{ detail.hidden ? '已隐藏' : '正常' }}</strong>
              </div>
            </div>
          </section>

          <section class="detail-block">
            <div class="block-head">
              <div>
                <p class="eyebrow">Answer</p>
                <h3>回答内容</h3>
              </div>
              <button type="button" class="text-btn" @click="copyAnswer">
                <AppIcon name="copy" :size="13" />
                复制
              </button>
            </div>
            <div class="answer-block">{{ detail.answer_text }}</div>
            <div class="feedback-row">
              <span>这次回答有帮助吗？</span>
              <button
                type="button"
                :class="['feedback-btn', { active: detail.feedback?.rating === 'up' }]"
                :disabled="feedbackPending"
                @click="applyFeedback('up')"
              >
                <AppIcon name="thumbUp" :size="14" />
                有帮助
              </button>
              <button
                type="button"
                :class="['feedback-btn', { active: detail.feedback?.rating === 'down' }]"
                :disabled="feedbackPending"
                @click="applyFeedback('down')"
              >
                <AppIcon name="thumbDown" :size="14" />
                没帮助
              </button>
              <span v-if="detail.feedback" class="muted-cell">
                已记录 {{ detail.feedback.rating === 'up' ? '正向' : '负向' }}反馈
              </span>
            </div>
            <div v-if="feedbackPanelOpen" class="feedback-box">
              <label>
                <span>补充说明（可选）</span>
                <input
                  v-model="feedbackReason"
                  maxlength="120"
                  placeholder="例如：引用不相关、步骤缺失…"
                />
              </label>
              <div class="feedback-actions">
                <button type="button" class="text-btn" @click="feedbackPanelOpen = false">
                  取消
                </button>
                <AppButton
                  size="sm"
                  variant="primary"
                  :loading="feedbackPending"
                  @click="applyFeedback('down')"
                >
                  提交反馈
                </AppButton>
              </div>
            </div>
          </section>
        </div>

        <section v-if="detail.ticket" class="detail-block ticket-link-block">
          <span class="ticket-link-icon"><AppIcon name="ticket" :size="18" /></span>
          <div>
            <p class="eyebrow">Linked ticket</p>
            <strong>#{{ detail.ticket.id }} {{ detail.ticket.subject }}</strong>
            <span class="status-pill" :class="`status-${detail.ticket.status}`">
              {{ TICKET_LABELS[detail.ticket.status] }}
            </span>
          </div>
          <RouterLink :to="`/tickets?ticket=${detail.ticket.id}`" class="btn btn-secondary btn-sm">
            打开工单
            <AppIcon name="arrowRight" :size="14" />
          </RouterLink>
        </section>

        <section v-if="detail.citations.length" class="detail-block">
          <div class="block-head">
            <div>
              <p class="eyebrow">Citations</p>
              <h3>引用快照</h3>
            </div>
            <span class="badge badge-soft">{{ detail.citations.length }} 条</span>
          </div>
          <div class="citation-stack">
            <details
              v-for="citation in detail.citations"
              :key="citation.id ?? citation.section_title"
              class="citation-detail"
            >
              <summary>
                <span class="citation-index">{{ citation.index ?? 1 }}</span>
                <span>
                  <strong>{{ citation.doc_title }}</strong>
                  <span>{{ citation.section_title }}</span>
                </span>
                <AppIcon name="chevronRight" :size="14" />
              </summary>
              <p>{{ citation.snippet }}</p>
              <small>{{ citation.knowledge_base_name }} · 版本 {{ citation.doc_version }}</small>
            </details>
          </div>
        </section>

        <section class="detail-block">
          <p class="eyebrow">Workflow</p>
          <h3>执行信息</h3>
          <div class="detail-meta-grid">
            <div>
              <span>停止生成</span><strong>{{ detail.workflow.stopped ? '是' : '否' }}</strong>
            </div>
            <div>
              <span>停止原因</span><strong>{{ detail.workflow.stop_reason || '—' }}</strong>
            </div>
            <div>
              <span>记录 ID</span><strong>#{{ detail.run_id }}</strong>
            </div>
            <div>
              <span>隐藏原因</span><strong>{{ detail.hidden_reason || '—' }}</strong>
            </div>
          </div>
        </section>

        <div class="drawer-danger-zone">
          <div>
            <strong>删除这条记录</strong>
            <span>删除后不可恢复，管理员审计记录也会同步移除。</span>
          </div>
          <AppButton
            size="sm"
            variant="danger"
            :loading="pendingRunId === detail.run_id"
            @click="removeRun(detail)"
          >
            删除
          </AppButton>
        </div>
      </template>
    </AppDrawer>
  </div>
</template>
