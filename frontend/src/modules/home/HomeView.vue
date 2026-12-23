<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { errorMessage } from '@/api'
import { workbenchApi } from '@/api/workbench'
import AppIcon from '@/components/ui/AppIcon.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import type { IconName } from '@/components/ui/icons'
import { useAuthStore } from '@/stores/auth'
import { useToastStore } from '@/stores/toasts'
import type { HomeSummary, QaOutcome, TicketStatus } from '@/types/workbench'

const auth = useAuthStore()
const toasts = useToastStore()

const summary = ref<HomeSummary | null>(null)
const loading = ref(false)
const failed = ref(false)

const OUTCOME_META: Record<QaOutcome, { label: string; tone: string }> = {
  answer: { label: '有据回答', tone: 'success' },
  weak: { label: '弱证据', tone: 'warning' },
  refusal: { label: '无依据拒答', tone: 'danger' },
  escalated: { label: '已转人工', tone: 'info' },
}
const TICKET_LABELS: Record<TicketStatus, string> = {
  pending: '待处理',
  replied: '已回复',
  closed: '已关闭',
  cancelled: '已取消',
}

const greeting = computed(() => {
  const hour = new Date().getHours()
  if (hour < 6) return '夜深了'
  if (hour < 12) return '上午好'
  if (hour < 18) return '下午好'
  return '晚上好'
})

const scopeText = computed(() => {
  if (auth.can('kb_manage_all')) return '你可以检索并管理全部知识库'
  if (auth.knowledgeBases.length > 0) return `你可以检索 ${auth.knowledgeBases.length} 个知识库`
  return '尚未获得知识库授权'
})

const roleViews = computed(() => {
  if (summary.value?.role_labels.length) return summary.value.role_labels
  return [auth.roleLabel]
})

const stats = computed(() => {
  const data = summary.value
  if (!data) return []
  const cards: {
    label: string
    value: string | number
    hint: string
    icon: IconName
    tone: string
    to: string
  }[] = [
    {
      label: '待处理工单',
      value: data.ticket_summary.pending,
      hint: `共 ${data.ticket_summary.total} 张工单`,
      icon: 'inboxTray',
      tone: 'warning',
      to: '/tickets',
    },
    {
      label: '已回复工单',
      value: data.ticket_summary.replied,
      hint: '等待用户确认或关闭',
      icon: 'chat',
      tone: 'info',
      to: '/tickets',
    },
    {
      label: '可访问知识库',
      value: data.knowledge_scope.length,
      hint: `${data.knowledge_scope.reduce((sum, kb) => sum + kb.document_count, 0)} 篇文档`,
      icon: 'layers',
      tone: 'success',
      to: '/qa',
    },
    {
      label: '最近问答',
      value: data.recent_runs.length,
      hint: '最近 5 次已完成的提问',
      icon: 'history',
      tone: 'primary',
      to: '/history',
    },
  ]
  if (data.document_health) {
    cards[2] = {
      label: '文档就绪率',
      value: data.document_health.total
        ? `${Math.round((data.document_health.ready / data.document_health.total) * 100)}%`
        : '—',
      hint: `${data.document_health.ready}/${data.document_health.total} 篇可检索`,
      icon: 'file',
      tone: 'success',
      to: '/docs',
    }
  }
  if (data.feedback_summary && data.feedback_summary.total > 0) {
    cards[3] = {
      label: '回答好评率',
      value: `${Math.round(data.feedback_summary.up_rate * 100)}%`,
      hint: `${data.feedback_summary.up} 好评 / ${data.feedback_summary.down} 差评`,
      icon: 'thumbUp',
      tone: 'primary',
      to: '/feedback',
    }
  }
  return cards
})

const quickActions = computed(() => {
  const actions: { label: string; hint: string; to: string; icon: IconName }[] = [
    { label: '发起提问', hint: '检索知识库并获取引用', to: '/qa', icon: 'spark' },
    { label: '查看工单', hint: '处理待办与用户回复', to: '/tickets', icon: 'ticket' },
    { label: '问答历史', hint: '回看回答与引用快照', to: '/history', icon: 'history' },
  ]
  if (auth.hasAnyRole('kb_admin', 'global_admin')) {
    actions.push({ label: '文档管理', hint: '维护文档与索引状态', to: '/docs', icon: 'file' })
  }
  if (auth.can('account_manage')) {
    actions.push({
      label: '账号与角色',
      hint: '管理账号和成员权限',
      to: '/accounts',
      icon: 'users',
    })
  }
  return actions
})

const accountRoleRows = computed(() => {
  const counts = summary.value?.account_summary?.role_counts
  if (!counts) return []
  const labels: Record<string, string> = {
    user: '普通用户',
    kb_admin: '知识库管理员',
    agent: '客服人员',
    global_admin: '全局管理员',
  }
  return Object.entries(counts).map(([role, count]) => ({
    role,
    label: labels[role] ?? role,
    count,
  }))
})

function formatTime(value: string): string {
  const date = new Date(/[zZ]$|[+-]\d\d:\d\d$/.test(value) ? value : `${value}Z`)
  const diff = Date.now() - date.getTime()
  if (diff < 60_000) return '刚刚'
  if (diff < 3_600_000) return `${Math.floor(diff / 60_000)} 分钟前`
  if (diff < 86_400_000) return `${Math.floor(diff / 3_600_000)} 小时前`
  return new Intl.DateTimeFormat('zh-CN', { month: '2-digit', day: '2-digit' }).format(date)
}

function outcomeLabel(outcome: QaOutcome): string {
  return OUTCOME_META[outcome]?.label ?? outcome
}

function outcomeTone(outcome: QaOutcome): string {
  return OUTCOME_META[outcome]?.tone ?? 'muted'
}

async function loadSummary(): Promise<void> {
  loading.value = true
  failed.value = false
  try {
    summary.value = await workbenchApi.homeSummary()
  } catch (error) {
    failed.value = true
    toasts.error(errorMessage(error, '工作台数据加载失败'))
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void loadSummary()
})
</script>

<template>
  <div class="stack-lg">
    <section class="hero-card home-hero">
      <div class="hero-card-main">
        <span class="home-eyebrow">
          <AppIcon name="spark" :size="14" />
          {{ auth.roleLabel }}工作台
        </span>
        <h2>{{ greeting }}，{{ auth.user?.name }}</h2>
        <p>{{ scopeText }}。从待办、最近问答和知识状态开始今天的工作。</p>
        <div class="hero-actions">
          <RouterLink to="/qa" class="btn btn-primary btn-md">
            <AppIcon name="chat" :size="16" />
            开始提问
          </RouterLink>
          <RouterLink to="/tickets" class="btn btn-secondary btn-md">
            <AppIcon name="ticket" :size="16" />
            处理工单
          </RouterLink>
        </div>
        <div class="hero-role-views">
          <span v-for="role in roleViews" :key="role" class="role-chip">{{ role }}</span>
        </div>
      </div>
      <div class="hero-scope">
        <div class="scope-row">
          <span>账号状态</span>
          <strong
            ><span class="status-dot" />{{
              auth.user?.status === 'active' ? '正常' : '已禁用'
            }}</strong
          >
        </div>
        <div class="scope-row">
          <span>全局角色</span>
          <strong>{{ auth.roleLabel }}</strong>
        </div>
        <div class="scope-row">
          <span>知识库范围</span>
          <strong>{{
            auth.can('kb_manage_all') ? '全部知识库' : `${auth.knowledgeBases.length} 个知识库`
          }}</strong>
        </div>
        <div class="scope-row">
          <span>待办工单</span>
          <strong>{{ summary?.ticket_summary.pending ?? '—' }}</strong>
        </div>
      </div>
    </section>

    <div v-if="loading && !summary" class="card home-loading">
      <span class="spinner" />
      正在汇总工作台数据…
    </div>
    <div v-else-if="failed && !summary" class="card home-loading">
      <AppIcon name="alert" :size="18" />
      工作台数据暂时不可用。
      <button type="button" class="text-btn" @click="loadSummary">重试</button>
    </div>
    <template v-else-if="summary">
      <div class="stat-grid">
        <RouterLink
          v-for="card in stats"
          :key="card.label"
          :to="card.to"
          :class="['stat-card', card.tone]"
        >
          <span class="stat-icon"><AppIcon :name="card.icon" :size="19" /></span>
          <span class="stat-main">
            <strong>{{ card.value }}</strong>
            <span>{{ card.label }}</span>
            <small>{{ card.hint }}</small>
          </span>
          <AppIcon name="arrowRight" :size="15" class="stat-arrow" />
        </RouterLink>
      </div>

      <section class="quick-action-row">
        <RouterLink
          v-for="action in quickActions"
          :key="action.to"
          :to="action.to"
          class="quick-action"
        >
          <span class="quick-action-icon"><AppIcon :name="action.icon" :size="17" /></span>
          <span>
            <strong>{{ action.label }}</strong>
            <small>{{ action.hint }}</small>
          </span>
          <AppIcon name="chevronRight" :size="14" />
        </RouterLink>
      </section>

      <div class="home-columns">
        <section class="card home-card">
          <div class="card-head">
            <div>
              <p class="eyebrow">Recent Q&amp;A</p>
              <h3>最近问答</h3>
            </div>
            <RouterLink to="/history" class="text-btn">
              全部历史
              <AppIcon name="arrowRight" :size="13" />
            </RouterLink>
          </div>
          <div v-if="summary.recent_runs.length" class="recent-run-list">
            <RouterLink
              v-for="run in summary.recent_runs"
              :key="run.run_id"
              :to="{ path: '/history', query: { run: String(run.run_id) } }"
              class="recent-run"
            >
              <span class="recent-run-main">
                <strong>{{ run.question }}</strong>
                <span>{{ run.answer_preview }}</span>
              </span>
              <span class="recent-run-side">
                <span :class="['status-pill', `outcome-${outcomeTone(run.outcome)}`]">
                  {{ outcomeLabel(run.outcome) }}
                </span>
                <small>{{ formatTime(run.created_at) }}</small>
              </span>
            </RouterLink>
          </div>
          <EmptyState
            v-else
            compact
            icon="chat"
            title="还没有问答记录"
            description="向知航助手提出第一个问题吧。"
          >
            <RouterLink to="/qa" class="btn btn-secondary btn-sm">去提问</RouterLink>
          </EmptyState>
        </section>

        <section class="card home-card">
          <div class="card-head">
            <div>
              <p class="eyebrow">Tickets</p>
              <h3>工单动态</h3>
            </div>
            <RouterLink to="/tickets" class="text-btn">
              工单中心
              <AppIcon name="arrowRight" :size="13" />
            </RouterLink>
          </div>
          <div v-if="summary.ticket_dynamics?.length" class="recent-run-list">
            <RouterLink
              v-for="ticket in summary.ticket_dynamics"
              :key="ticket.id"
              :to="{ path: '/tickets', query: { ticket: String(ticket.id) } }"
              class="recent-run"
            >
              <span class="recent-run-main">
                <strong>#{{ ticket.id }} {{ ticket.subject }}</strong>
                <span>{{ ticket.creator_name }} · {{ ticket.last_message_preview }}</span>
              </span>
              <span class="recent-run-side">
                <span :class="['status-pill', `status-${ticket.status}`]">
                  {{ TICKET_LABELS[ticket.status] }}
                </span>
                <small>{{ formatTime(ticket.updated_at) }}</small>
              </span>
            </RouterLink>
          </div>
          <EmptyState
            v-else
            compact
            icon="ticket"
            title="暂无工单动态"
            description="AI 拒答或用户手动提交后会出现在这里。"
          />
        </section>
      </div>

      <div class="home-columns">
        <section class="card home-card">
          <div class="card-head">
            <div>
              <p class="eyebrow">Knowledge scope</p>
              <h3>知识库范围</h3>
            </div>
            <span class="badge badge-soft">{{ summary.knowledge_scope.length }} 个</span>
          </div>
          <div v-if="summary.knowledge_scope.length" class="kb-scope-grid">
            <div
              v-for="kb in summary.knowledge_scope"
              :key="kb.id"
              class="kb-scope-card"
              :style="{ '--kb-color': kb.color || 'var(--primary)' }"
            >
              <span class="kb-scope-mark"><AppIcon name="book" :size="16" /></span>
              <strong>{{ kb.name }}</strong>
              <span>{{ kb.description || '暂无描述' }}</span>
              <small>{{ kb.document_count }} 篇文档</small>
            </div>
          </div>
          <EmptyState
            v-else
            compact
            icon="layers"
            title="暂无知识库授权"
            description="请联系管理员加入知识库成员。"
          />
        </section>

        <section class="card home-card">
          <div class="card-head">
            <div>
              <p class="eyebrow">Quick ask</p>
              <h3>快捷提问</h3>
            </div>
            <RouterLink to="/qa" class="text-btn">
              自由提问
              <AppIcon name="arrowRight" :size="13" />
            </RouterLink>
          </div>
          <div v-if="summary.quick_questions.length" class="quick-question-list">
            <RouterLink
              v-for="question in summary.quick_questions"
              :key="question"
              :to="{ path: '/qa', query: { q: question } }"
              class="quick-question"
            >
              <AppIcon name="spark" :size="14" />
              <span>{{ question }}</span>
              <AppIcon name="arrowRight" :size="13" />
            </RouterLink>
          </div>
          <EmptyState
            v-else
            compact
            icon="spark"
            title="暂无推荐问题"
            description="直接去问答页输入你的问题。"
          />
        </section>
      </div>

      <div
        v-if="summary.document_health || summary.feedback_summary || summary.account_summary"
        class="home-columns home-columns-3"
      >
        <section v-if="summary.document_health" class="card home-card">
          <div class="card-head">
            <div>
              <p class="eyebrow">Documents</p>
              <h3>文档健康</h3>
            </div>
            <RouterLink to="/docs" class="text-btn">管理</RouterLink>
          </div>
          <div class="health-total">
            <strong>{{ summary.document_health.ready }}</strong>
            <span>/ {{ summary.document_health.total }} 篇可检索</span>
          </div>
          <div class="health-bar">
            <span
              :style="{
                width: summary.document_health.total
                  ? `${(summary.document_health.ready / summary.document_health.total) * 100}%`
                  : '0%',
              }"
            />
          </div>
          <div class="health-legend">
            <span><i class="dot success" />就绪 {{ summary.document_health.ready }}</span>
            <span><i class="dot warning" />处理中 {{ summary.document_health.parsing }}</span>
            <span><i class="dot danger" />失败 {{ summary.document_health.failed }}</span>
          </div>
        </section>

        <section v-if="summary.feedback_summary" class="card home-card">
          <div class="card-head">
            <div>
              <p class="eyebrow">Feedback</p>
              <h3>回答反馈</h3>
            </div>
            <RouterLink to="/feedback" class="text-btn">洞察</RouterLink>
          </div>
          <div class="feedback-score">
            <strong>{{ Math.round(summary.feedback_summary.up_rate * 100) }}%</strong>
            <span>好评率</span>
          </div>
          <div class="feedback-split">
            <span class="up"
              ><AppIcon name="thumbUp" :size="14" />{{ summary.feedback_summary.up }}</span
            >
            <span class="down"
              ><AppIcon name="thumbDown" :size="14" />{{ summary.feedback_summary.down }}</span
            >
            <span class="muted-cell">共 {{ summary.feedback_summary.total }} 条</span>
          </div>
        </section>

        <section v-if="summary.account_summary" class="card home-card">
          <div class="card-head">
            <div>
              <p class="eyebrow">Accounts</p>
              <h3>账号概览</h3>
            </div>
            <RouterLink to="/accounts" class="text-btn">管理</RouterLink>
          </div>
          <div class="health-total">
            <strong>{{ summary.account_summary.active }}</strong>
            <span>/ {{ summary.account_summary.total }} 个启用账号</span>
          </div>
          <div class="account-role-list">
            <span v-for="row in accountRoleRows" :key="row.role">
              <span>{{ row.label }}</span>
              <strong>{{ row.count }}</strong>
            </span>
          </div>
        </section>
      </div>
    </template>
  </div>
</template>
