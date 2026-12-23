<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { errorMessage } from '@/api'
import { feedbackApi } from '@/api/feedback'
import AppDrawer from '@/components/ui/AppDrawer.vue'
import AppIcon from '@/components/ui/AppIcon.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import UserAvatar from '@/components/ui/UserAvatar.vue'
import { useAuthStore } from '@/stores/auth'
import { useToastStore } from '@/stores/toasts'
import type {
  FeedbackDetail,
  FeedbackListItem,
  FeedbackListQuery,
  FeedbackStats,
  FeedbackStatsQuery,
} from '@/types/feedback'
import type { FeedbackRating, QaOutcome } from '@/types/workbench'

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
const EMPTY_STATS: FeedbackStats = {
  total: 0,
  up: 0,
  down: 0,
  up_rate: 0,
  top_reasons: [],
}

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const toasts = useToastStore()

const loading = ref(false)
const statsLoading = ref(false)
const items = ref<FeedbackListItem[]>([])
const total = ref(0)
const page = ref(1)
const keyword = ref('')
const appliedKeyword = ref('')
const ratingFilter = ref<FeedbackRating | ''>('')
const outcomeFilter = ref<QaOutcome | ''>('')
const reasonFilter = ref('')
const rangePreset = ref<'' | '7' | '30'>('')
const stats = ref<FeedbackStats>({ ...EMPTY_STATS })

const detailOpen = ref(false)
const detailLoading = ref(false)
const detail = ref<FeedbackDetail | null>(null)

const pageCount = computed(() => Math.max(1, Math.ceil(total.value / PAGE_SIZE)))
const canReadAll = computed(() => auth.can('feedback_read_all'))
const upRateText = computed(() => `${(stats.value.up_rate * 100).toFixed(1)}%`)
const activeFilters = computed(() =>
  Boolean(
    ratingFilter.value ||
    outcomeFilter.value ||
    reasonFilter.value ||
    rangePreset.value ||
    appliedKeyword.value,
  ),
)
const feedbackFromQuery = computed(() => {
  const raw = route.query.feedback
  const value = Array.isArray(raw) ? raw[0] : raw
  const parsed = value ? Number(value) : null
  return parsed && Number.isFinite(parsed) ? parsed : null
})
const maxReasonCount = computed(() =>
  stats.value.top_reasons.reduce((max, item) => Math.max(max, item.count), 0),
)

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

function reasonWidth(count: number): string {
  if (!maxReasonCount.value) return '0%'
  return `${Math.max(6, Math.round((count / maxReasonCount.value) * 100))}%`
}

function buildQuery(): FeedbackListQuery {
  return {
    page: page.value,
    page_size: PAGE_SIZE,
    q: appliedKeyword.value,
    rating: ratingFilter.value,
    outcome: outcomeFilter.value,
    reason: reasonFilter.value,
    ...dateRange(),
  }
}

function buildStatsQuery(): FeedbackStatsQuery {
  return {
    q: appliedKeyword.value,
    rating: ratingFilter.value,
    outcome: outcomeFilter.value,
    reason: reasonFilter.value,
    ...dateRange(),
  }
}

async function loadList(): Promise<void> {
  loading.value = true
  try {
    const data = await feedbackApi.feedbacks(buildQuery())
    items.value = data.items
    total.value = data.total
    if (page.value > pageCount.value) {
      page.value = pageCount.value
      await loadList()
    }
  } catch (error) {
    toasts.error(errorMessage(error, '反馈列表加载失败'))
  } finally {
    loading.value = false
  }
}

async function loadStats(): Promise<void> {
  statsLoading.value = true
  try {
    stats.value = await feedbackApi.stats(buildStatsQuery())
  } catch (error) {
    toasts.error(errorMessage(error, '反馈统计加载失败'))
  } finally {
    statsLoading.value = false
  }
}

async function refreshAll(): Promise<void> {
  await Promise.all([loadList(), loadStats()])
}

function applySearch(): void {
  appliedKeyword.value = keyword.value.trim()
  page.value = 1
  void refreshAll()
}

function setRating(rating: FeedbackRating | ''): void {
  if (ratingFilter.value === rating) return
  ratingFilter.value = rating
  page.value = 1
  void refreshAll()
}

function setOutcome(outcome: QaOutcome | ''): void {
  outcomeFilter.value = outcomeFilter.value === outcome ? '' : outcome
  page.value = 1
  void refreshAll()
}

function setRange(preset: '' | '7' | '30'): void {
  rangePreset.value = rangePreset.value === preset ? '' : preset
  page.value = 1
  void refreshAll()
}

function setReason(reason: string): void {
  reasonFilter.value = reasonFilter.value === reason ? '' : reason
  page.value = 1
  void refreshAll()
}

function resetFilters(): void {
  keyword.value = ''
  appliedKeyword.value = ''
  ratingFilter.value = ''
  outcomeFilter.value = ''
  reasonFilter.value = ''
  rangePreset.value = ''
  page.value = 1
  void refreshAll()
}

function changePage(next: number): void {
  if (next < 1 || next > pageCount.value || next === page.value) return
  page.value = next
  void loadList()
}

async function openDetail(feedbackId: number, syncUrl = true): Promise<void> {
  if (!Number.isFinite(feedbackId) || feedbackId <= 0) return
  detailOpen.value = true
  detail.value = null
  detailLoading.value = true
  if (syncUrl && feedbackFromQuery.value !== feedbackId) {
    await router.replace({ path: '/feedback', query: { feedback: String(feedbackId) } })
  }
  try {
    detail.value = await feedbackApi.feedback(feedbackId)
  } catch (error) {
    toasts.error(errorMessage(error, '反馈详情加载失败'))
    closeDetail(false)
  } finally {
    detailLoading.value = false
  }
}

function closeDetail(syncUrl = true): void {
  detailOpen.value = false
  detail.value = null
  if (syncUrl && feedbackFromQuery.value !== null) {
    void router.replace({ path: '/feedback' })
  }
}

watch(
  feedbackFromQuery,
  (feedbackId) => {
    const different = detail.value !== null && detail.value.id !== feedbackId
    if (feedbackId && (!detailOpen.value || different)) {
      void openDetail(feedbackId, false)
    } else if (!feedbackId && detailOpen.value) {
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
    <div class="metric-grid">
      <div class="metric-card info">
        <span class="metric-icon"><AppIcon name="inbox" :size="18" /></span>
        <span class="metric-main">
          <strong>{{ statsLoading ? '—' : stats.total }}</strong>
          <span>{{ canReadAll ? '全部反馈' : '管理知识库反馈' }}</span>
        </span>
      </div>
      <div class="metric-card success">
        <span class="metric-icon"><AppIcon name="thumbUp" :size="18" /></span>
        <span class="metric-main">
          <strong>{{ statsLoading ? '—' : stats.up }}</strong>
          <span>有帮助</span>
        </span>
      </div>
      <div class="metric-card danger">
        <span class="metric-icon"><AppIcon name="thumbDown" :size="18" /></span>
        <span class="metric-main">
          <strong>{{ statsLoading ? '—' : stats.down }}</strong>
          <span>没帮助</span>
        </span>
      </div>
      <div class="metric-card warning">
        <span class="metric-icon"><AppIcon name="spark" :size="18" /></span>
        <span class="metric-main">
          <strong>{{ statsLoading ? '—' : upRateText }}</strong>
          <span>有帮助率</span>
        </span>
      </div>
    </div>

    <div class="card reason-panel">
      <div class="reason-panel-head">
        <div>
          <p class="eyebrow">Top reasons</p>
          <h3>主要原因</h3>
        </div>
        <span class="micro-text">点击原因可筛选对应反馈</span>
      </div>
      <div v-if="stats.top_reasons.length" class="reason-bars">
        <button
          v-for="item in stats.top_reasons"
          :key="item.reason"
          type="button"
          :class="['reason-bar', { active: reasonFilter === item.reason }]"
          @click="setReason(item.reason)"
        >
          <span class="reason-bar-label">{{ item.reason }}</span>
          <span class="reason-bar-track">
            <span class="reason-bar-fill" :style="{ width: reasonWidth(item.count) }" />
          </span>
          <span class="reason-bar-count">{{ item.count }}</span>
        </button>
      </div>
      <p v-else class="micro-text">当前筛选范围内暂无填写原因的点踩反馈。</p>
    </div>

    <div class="card toolbar feedback-toolbar">
      <div class="filter-chips">
        <button
          type="button"
          :class="['filter-chip', { active: ratingFilter === '' }]"
          @click="setRating('')"
        >
          全部
        </button>
        <button
          type="button"
          :class="['filter-chip', { active: ratingFilter === 'up' }]"
          @click="setRating('up')"
        >
          <AppIcon name="thumbUp" :size="13" />
          有帮助
        </button>
        <button
          type="button"
          :class="['filter-chip', { active: ratingFilter === 'down' }]"
          @click="setRating('down')"
        >
          <AppIcon name="thumbDown" :size="13" />
          没帮助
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
            placeholder="搜索问题或回答…"
            @keydown.enter.prevent="applySearch"
          />
        </label>
        <button type="button" class="btn btn-ghost btn-sm" @click="applySearch">搜索</button>
        <button v-if="activeFilters" type="button" class="text-btn" @click="resetFilters">
          清除筛选
        </button>
        <button type="button" class="icon-btn" title="刷新" @click="refreshAll">
          <AppIcon name="refresh" :size="16" />
        </button>
      </div>
    </div>

    <div class="card table-card">
      <div class="table-scroll">
        <table class="feedback-table">
          <thead>
            <tr>
              <th>问题</th>
              <th>评价</th>
              <th>原因</th>
              <th>用户</th>
              <th>结果</th>
              <th>知识库</th>
              <th>时间</th>
              <th class="right">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading">
              <td colspan="8">
                <div class="table-loading">
                  <span class="spinner" aria-hidden="true" />
                  正在加载反馈…
                </div>
              </td>
            </tr>
            <tr v-else-if="items.length === 0">
              <td colspan="8">
                <EmptyState
                  compact
                  icon="inbox"
                  :title="activeFilters ? '没有匹配的反馈' : '暂无反馈'"
                  :description="
                    activeFilters
                      ? '调整筛选条件后再试。'
                      : '用户点赞、点踩与反馈原因将在这里汇总。'
                  "
                />
              </td>
            </tr>
            <template v-else>
              <tr
                v-for="item in items"
                :key="item.id"
                class="clickable-row"
                @click="openDetail(item.id)"
              >
                <td>
                  <div class="feedback-question">
                    <strong>{{ item.question }}</strong>
                    <span>{{ item.answer_preview || '暂无回答摘要' }}</span>
                  </div>
                </td>
                <td>
                  <span :class="['feedback-pill', item.rating]">
                    <AppIcon :name="item.rating === 'up' ? 'thumbUp' : 'thumbDown'" :size="13" />
                    {{ item.rating_label }}
                  </span>
                </td>
                <td>
                  <span v-if="item.reason" class="reason-text" :title="item.reason">
                    {{ item.reason }}
                  </span>
                  <span v-else class="muted-cell">—</span>
                </td>
                <td>
                  <span class="person-cell">
                    <UserAvatar
                      :name="item.user_name"
                      :avatar-key="item.user_avatar_key"
                      size="xs"
                    />
                    {{ item.user_name }}
                  </span>
                </td>
                <td>
                  <span :class="['status-pill', `outcome-${outcomeTone(item.outcome)}`]">
                    {{ outcomeLabel(item.outcome) }}
                  </span>
                </td>
                <td>
                  <div v-if="item.knowledge_bases.length" class="feedback-kbs">
                    <span
                      v-for="kb in item.knowledge_bases.slice(0, 2)"
                      :key="kb.id"
                      class="kb-chip"
                    >
                      {{ kb.name }}
                    </span>
                    <span v-if="item.knowledge_bases.length > 2" class="kb-chip muted">
                      +{{ item.knowledge_bases.length - 2 }}
                    </span>
                  </div>
                  <span v-else class="muted-cell">—</span>
                </td>
                <td class="muted-cell">{{ formatTime(item.created_at) }}</td>
                <td class="right" @click.stop>
                  <button type="button" class="text-btn" @click="openDetail(item.id)">详情</button>
                </td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>
      <div v-if="total > PAGE_SIZE" class="table-foot">
        <span>共 {{ total }} 条反馈</span>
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
      :title="detail ? detail.question : '反馈详情'"
      :subtitle="
        detail
          ? `${detail.user.name} · ${detail.rating_label} · ${formatTime(detail.created_at)}`
          : '正在加载…'
      "
      wide
      @close="closeDetail()"
    >
      <div v-if="detailLoading && !detail" class="table-loading">
        <span class="spinner" aria-hidden="true" />
        正在加载反馈详情…
      </div>
      <template v-else-if="detail">
        <div class="detail-grid">
          <section class="detail-block">
            <div class="block-head">
              <div>
                <p class="eyebrow">Feedback</p>
                <h3>评价信息</h3>
              </div>
              <span :class="['feedback-pill', detail.rating]">
                <AppIcon :name="detail.rating === 'up' ? 'thumbUp' : 'thumbDown'" :size="13" />
                {{ detail.rating_label }}
              </span>
            </div>
            <div class="feedback-reason-box">
              <span>用户填写的原因</span>
              <p>{{ detail.reason || '用户未填写具体原因。' }}</p>
            </div>
            <div class="detail-meta-grid">
              <div>
                <span>评价用户</span><strong>{{ detail.user.name }}</strong>
              </div>
              <div>
                <span>回答类型</span><strong>{{ outcomeLabel(detail.outcome) }}</strong>
              </div>
              <div>
                <span>评价时间</span><strong>{{ formatTime(detail.created_at) }}</strong>
              </div>
              <div>
                <span>更新时间</span><strong>{{ formatTime(detail.updated_at) }}</strong>
              </div>
            </div>
          </section>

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
          </section>
        </div>

        <section class="detail-block">
          <p class="eyebrow">Answer</p>
          <h3>回答内容</h3>
          <div class="answer-block">{{ detail.answer_text || '该次回答没有正文。' }}</div>
          <div v-if="detail.knowledge_bases.length" class="feedback-kbs">
            <span v-for="kb in detail.knowledge_bases" :key="kb.id" class="kb-chip">
              {{ kb.name }}
            </span>
          </div>
        </section>

        <section v-if="detail.ticket" class="detail-block ticket-link-block">
          <span class="ticket-link-icon"><AppIcon name="ticket" :size="18" /></span>
          <div>
            <p class="eyebrow">Linked ticket</p>
            <strong>#{{ detail.ticket.id }} {{ detail.ticket.subject }}</strong>
            <span class="status-pill" :class="`status-${detail.ticket.status}`">
              {{ detail.ticket.status_label }}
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
              <small> {{ citation.knowledge_base_name }} · 版本 {{ citation.doc_version }} </small>
            </details>
          </div>
        </section>
      </template>
      <template #footer>
        <button type="button" class="btn btn-ghost" @click="closeDetail()">关闭</button>
      </template>
    </AppDrawer>
  </div>
</template>
