<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { errorMessage } from '@/api'
import { workbenchApi, type TicketListQuery } from '@/api/workbench'
import AppButton from '@/components/ui/AppButton.vue'
import AppDialog from '@/components/ui/AppDialog.vue'
import AppDrawer from '@/components/ui/AppDrawer.vue'
import AppIcon from '@/components/ui/AppIcon.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import UserAvatar from '@/components/ui/UserAvatar.vue'
import type { IconName } from '@/components/ui/icons'
import { useAuthStore } from '@/stores/auth'
import { useToastStore } from '@/stores/toasts'
import type {
  Ticket,
  TicketDetail,
  TicketMessage,
  TicketSource,
  TicketStatus,
} from '@/types/workbench'

const auth = useAuthStore()
const toasts = useToastStore()
const route = useRoute()
const router = useRouter()

const PAGE_SIZE = 20
const STATUS_META: Record<TicketStatus, { label: string; tone: string; icon: IconName }> = {
  pending: { label: '待处理', tone: 'warning', icon: 'history' },
  replied: { label: '已回复', tone: 'info', icon: 'chat' },
  closed: { label: '已关闭', tone: 'success', icon: 'check' },
  cancelled: { label: '已取消', tone: 'muted', icon: 'close' },
}

const loading = ref(false)
const tickets = ref<Ticket[]>([])
const total = ref(0)
const page = ref(1)
const statusFilter = ref<TicketStatus | ''>('')
const sourceFilter = ref<TicketSource | ''>('')
const keyword = ref('')
const appliedKeyword = ref('')
const sort = ref<'updated_at_desc' | 'created_at_desc'>('updated_at_desc')
const summary = ref({ total: 0, pending: 0, replied: 0, closed: 0, cancelled: 0 })

const detailOpen = ref(false)
const detailLoading = ref(false)
const detail = ref<TicketDetail | null>(null)
const messages = ref<TicketMessage[]>([])
const messagesLoading = ref(false)
const replyBody = ref('')
const replyInternal = ref(false)
const actionPending = ref(false)

const createOpen = ref(false)
const createPending = ref(false)
const createForm = reactive({
  subject: '',
  question: '',
  knowledge_base_id: '' as number | '',
  scope_text: '',
})

const pageCount = computed(() => Math.max(1, Math.ceil(total.value / PAGE_SIZE)))
const activeFilters = computed(() =>
  Boolean(statusFilter.value || sourceFilter.value || appliedKeyword.value),
)
const canReply = computed(() => Boolean(detail.value?.permissions.can_reply))
const canClose = computed(() => Boolean(detail.value?.permissions.can_close))
const canCancel = computed(() => Boolean(detail.value?.permissions.can_cancel))
const canAddMessage = computed(() => Boolean(detail.value?.permissions.can_add_message))
const canViewInternal = computed(() => Boolean(detail.value?.permissions.can_view_internal))
const isReadOnlyGlobal = computed(() => auth.hasRole('global_admin') && !auth.can('ticket_reply'))
const ticketFromQuery = computed(() => {
  const raw = route.query.ticket
  const value = Array.isArray(raw) ? raw[0] : raw
  return value ? Number(value) : null
})

const metrics = computed(() =>
  (['pending', 'replied', 'closed', 'cancelled'] as TicketStatus[]).map((status) => ({
    status,
    value: summary.value[status],
    ...STATUS_META[status],
  })),
)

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

function statusClass(status: TicketStatus): string {
  return `status-${status}`
}

function buildQuery(): TicketListQuery {
  return {
    page: page.value,
    page_size: PAGE_SIZE,
    status: statusFilter.value,
    source: sourceFilter.value,
    q: appliedKeyword.value,
    sort: sort.value,
  }
}

async function loadSummary(): Promise<void> {
  try {
    const data = await workbenchApi.homeSummary()
    summary.value = data.ticket_summary
  } catch {
    // 指标失败不阻塞列表。
  }
}

async function loadTickets(): Promise<void> {
  loading.value = true
  try {
    const data = await workbenchApi.tickets(buildQuery())
    tickets.value = data.items
    total.value = data.total
    if (page.value > pageCount.value) {
      page.value = pageCount.value
      await loadTickets()
    }
  } catch (error) {
    toasts.error(errorMessage(error, '工单列表加载失败'))
  } finally {
    loading.value = false
  }
}

async function refreshAll(): Promise<void> {
  await Promise.all([loadTickets(), loadSummary()])
}

function applyFilters(): void {
  appliedKeyword.value = keyword.value.trim()
  page.value = 1
  void loadTickets()
}

function setStatus(status: TicketStatus | ''): void {
  statusFilter.value = statusFilter.value === status ? '' : status
  page.value = 1
  void loadTickets()
}

function resetFilters(): void {
  statusFilter.value = ''
  sourceFilter.value = ''
  keyword.value = ''
  appliedKeyword.value = ''
  page.value = 1
  void loadTickets()
}

function changePage(next: number): void {
  if (next < 1 || next > pageCount.value || next === page.value) return
  page.value = next
  void loadTickets()
}

async function loadDetail(ticketId: number): Promise<void> {
  detailLoading.value = true
  try {
    detail.value = await workbenchApi.ticketDetail(ticketId)
    replyInternal.value = false
  } catch (error) {
    toasts.error(errorMessage(error, '工单详情加载失败'))
    closeDetail()
  } finally {
    detailLoading.value = false
  }
}

async function loadMessages(ticketId: number): Promise<void> {
  messagesLoading.value = true
  try {
    const data = await workbenchApi.ticketMessages(ticketId)
    messages.value = data.items
  } catch (error) {
    toasts.error(errorMessage(error, '工单消息加载失败'))
  } finally {
    messagesLoading.value = false
  }
}

async function openTicket(ticketId: number, syncUrl = true): Promise<void> {
  if (!Number.isFinite(ticketId) || ticketId <= 0) return
  detailOpen.value = true
  detail.value = null
  messages.value = []
  replyBody.value = ''
  if (syncUrl && ticketFromQuery.value !== ticketId) {
    await router.replace({ path: '/tickets', query: { ticket: String(ticketId) } })
  }
  await Promise.all([loadDetail(ticketId), loadMessages(ticketId)])
}

function closeDetail(): void {
  detailOpen.value = false
  detail.value = null
  messages.value = []
  replyBody.value = ''
  if (ticketFromQuery.value !== null) {
    void router.replace({ path: '/tickets' })
  }
}

async function reloadDetail(): Promise<void> {
  if (!detail.value) return
  await Promise.all([loadDetail(detail.value.id), loadMessages(detail.value.id)])
  await Promise.all([loadTickets(), loadSummary()])
}

async function sendReply(): Promise<void> {
  const body = replyBody.value.trim()
  if (!detail.value || !body) {
    toasts.push('请输入回复内容')
    return
  }
  actionPending.value = true
  try {
    await workbenchApi.replyTicket(detail.value.id, body, replyInternal.value)
    replyBody.value = ''
    toasts.success(replyInternal.value ? '内部备注已记录' : '回复已发送')
    await reloadDetail()
  } catch (error) {
    toasts.error(errorMessage(error, '发送失败'))
  } finally {
    actionPending.value = false
  }
}

async function cancelTicket(): Promise<void> {
  if (!detail.value) return
  if (!window.confirm(`确认取消工单 #${detail.value.id}？取消后不可继续回复。`)) return
  actionPending.value = true
  try {
    detail.value = await workbenchApi.cancelTicket(detail.value.id)
    toasts.success('工单已取消')
    await reloadDetail()
  } catch (error) {
    toasts.error(errorMessage(error, '取消失败'))
  } finally {
    actionPending.value = false
  }
}

async function closeTicket(): Promise<void> {
  if (!detail.value) return
  if (!window.confirm(`确认关闭工单 #${detail.value.id}？`)) return
  actionPending.value = true
  try {
    detail.value = await workbenchApi.closeTicket(detail.value.id)
    toasts.success('工单已关闭')
    await reloadDetail()
  } catch (error) {
    toasts.error(errorMessage(error, '关闭失败'))
  } finally {
    actionPending.value = false
  }
}

function openCreate(): void {
  createForm.subject = ''
  createForm.question = ''
  createForm.knowledge_base_id = auth.knowledgeBases[0]?.id ?? ''
  createForm.scope_text = ''
  createOpen.value = true
}

async function submitCreate(): Promise<void> {
  const subject = createForm.subject.trim()
  const question = createForm.question.trim()
  if (!subject || !question) {
    toasts.push('请填写工单标题和问题描述')
    return
  }
  createPending.value = true
  try {
    const ticket = await workbenchApi.createTicket({
      subject,
      question,
      knowledge_base_id: createForm.knowledge_base_id || null,
      scope_text: createForm.scope_text.trim(),
      reason: 'manual',
    })
    createOpen.value = false
    toasts.success(`工单 #${ticket.id} 已创建`)
    await refreshAll()
    await openTicket(ticket.id)
  } catch (error) {
    toasts.error(errorMessage(error, '创建工单失败'))
  } finally {
    createPending.value = false
  }
}

watch(
  ticketFromQuery,
  (ticketId) => {
    const differentTicket = detail.value !== null && detail.value.id !== ticketId
    if (ticketId && (!detailOpen.value || differentTicket)) {
      void openTicket(ticketId, false)
    } else if (!ticketId && detailOpen.value) {
      closeDetail()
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
      <button
        v-for="item in metrics"
        :key="item.status"
        type="button"
        :class="[
          'metric-card',
          'metric-button',
          item.tone,
          { selected: statusFilter === item.status },
        ]"
        @click="setStatus(item.status)"
      >
        <span class="metric-icon"><AppIcon :name="item.icon" :size="18" /></span>
        <span class="metric-main">
          <strong>{{ item.value }}</strong>
          <span>{{ item.label }}</span>
        </span>
      </button>
      <div class="metric-spacer" />
      <div class="metric-total">
        <span>当前范围共</span>
        <strong>{{ summary.total }}</strong>
        <span>张工单</span>
      </div>
    </div>

    <div class="card toolbar">
      <div class="filter-chips">
        <button
          type="button"
          :class="['filter-chip', { active: statusFilter === '' }]"
          @click="setStatus('')"
        >
          全部
        </button>
        <button
          v-for="item in metrics"
          :key="item.status"
          type="button"
          :class="['filter-chip', { active: statusFilter === item.status }]"
          @click="setStatus(item.status)"
        >
          {{ item.label }}
        </button>
      </div>
      <div class="toolbar-right">
        <label class="search-shell">
          <AppIcon name="search" :size="15" />
          <input
            v-model="keyword"
            type="search"
            placeholder="搜索工单标题、编号或问题…"
            @keydown.enter.prevent="applyFilters"
          />
        </label>
        <select v-model="sourceFilter" class="select-sm" @change="applyFilters">
          <option value="">全部来源</option>
          <option value="auto">AI 转人工</option>
          <option value="manual">手动创建</option>
        </select>
        <select v-model="sort" class="select-sm" @change="applyFilters">
          <option value="updated_at_desc">最近更新</option>
          <option value="created_at_desc">最近创建</option>
        </select>
        <button v-if="activeFilters" type="button" class="text-btn" @click="resetFilters">
          清除筛选
        </button>
        <AppButton size="sm" variant="primary" @click="openCreate">
          <AppIcon name="plus" :size="15" />
          新建工单
        </AppButton>
      </div>
    </div>

    <div class="card table-card">
      <div class="table-scroll">
        <table class="ticket-table">
          <thead>
            <tr>
              <th>工单</th>
              <th>来源</th>
              <th>状态</th>
              <th>创建人</th>
              <th>最近更新</th>
              <th class="right">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading">
              <td colspan="6"><div class="table-loading">正在加载工单…</div></td>
            </tr>
            <tr v-else-if="!tickets.length">
              <td colspan="6">
                <EmptyState
                  compact
                  icon="ticket"
                  title="暂无符合条件的工单"
                  :description="
                    activeFilters
                      ? '试试清除筛选条件，或创建一张新工单。'
                      : 'AI 拒答转人工后会出现在这里。'
                  "
                />
              </td>
            </tr>
            <tr
              v-for="ticket in tickets"
              v-else
              :key="ticket.id"
              class="clickable-row"
              @click="openTicket(ticket.id)"
            >
              <td>
                <div class="ticket-cell">
                  <span class="ticket-id">#{{ ticket.id }}</span>
                  <strong>
                    {{ ticket.subject }}
                    <span v-if="ticket.has_unread_notification" class="unread-dot" />
                  </strong>
                  <span class="ticket-preview">{{ ticket.last_message_preview }}</span>
                  <span v-if="ticket.knowledge_base_name" class="ticket-kb">
                    <AppIcon name="book" :size="12" />
                    {{ ticket.knowledge_base_name }}
                  </span>
                </div>
              </td>
              <td>
                <span class="source-pill">{{ ticket.source_label }}</span>
              </td>
              <td>
                <span :class="['status-pill', statusClass(ticket.status)]">
                  {{ ticket.status_label }}
                </span>
              </td>
              <td>
                <div class="person-cell">
                  <UserAvatar
                    :name="ticket.creator_name"
                    :avatar-key="ticket.creator_avatar_key"
                    size="xs"
                  />
                  {{ ticket.creator_name }}
                </div>
              </td>
              <td class="muted-cell">
                {{ formatTime(ticket.last_message_at ?? ticket.updated_at) }}
              </td>
              <td class="right" @click.stop>
                <button type="button" class="text-btn" @click="openTicket(ticket.id)">
                  查看详情
                  <AppIcon name="chevronRight" :size="13" />
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-if="total > 0" class="table-foot">
        <span>共 {{ total }} 张工单 · 第 {{ page }}/{{ pageCount }} 页</span>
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
      :title="detail ? `工单 #${detail.id} · ${detail.subject}` : '工单详情'"
      :subtitle="
        detail
          ? `${detail.source_label} · ${detail.creator_name} · ${formatTime(detail.created_at)}`
          : '正在加载…'
      "
      wide
      @close="closeDetail"
    >
      <div v-if="detailLoading && !detail" class="table-loading">正在加载工单详情…</div>
      <template v-else-if="detail">
        <div class="ticket-detail-head">
          <span :class="['status-pill', statusClass(detail.status)]">{{
            detail.status_label
          }}</span>
          <span class="source-pill">{{ detail.source_label }}</span>
          <span class="detail-time">
            <AppIcon name="clock" :size="13" />
            更新于 {{ formatTime(detail.updated_at) }}
          </span>
          <span v-if="isReadOnlyGlobal" class="readonly-pill">只读视图</span>
        </div>

        <div class="detail-grid">
          <section class="detail-block">
            <p class="eyebrow">Ticket</p>
            <h3>问题描述</h3>
            <p class="detail-question">{{ detail.question }}</p>
            <div class="detail-meta-grid">
              <div>
                <span>知识库</span><strong>{{ detail.knowledge_base_name || '未关联' }}</strong>
              </div>
              <div>
                <span>创建人</span><strong>{{ detail.creator_name }}</strong>
              </div>
              <div>
                <span>来源</span><strong>{{ detail.source_label }}</strong>
              </div>
              <div>
                <span>关联问答</span
                ><strong>{{ detail.qa_run_id ? `#${detail.qa_run_id}` : '—' }}</strong>
              </div>
              <div>
                <span>检索范围</span><strong>{{ detail.scope_text || '—' }}</strong>
              </div>
              <div>
                <span>转人工原因</span><strong>{{ detail.reason || '—' }}</strong>
              </div>
            </div>
          </section>

          <section v-if="detail.creator_context" class="detail-block">
            <p class="eyebrow">Requester</p>
            <h3>创建人上下文</h3>
            <div class="context-row">
              <span>角色</span>
              <div class="context-tags">
                <span v-for="role in detail.creator_context.roles" :key="role" class="mini-tag">
                  {{ role }}
                </span>
                <span v-if="!detail.creator_context.roles.length" class="muted-cell">无</span>
              </div>
            </div>
            <div class="context-row">
              <span>知识库</span>
              <div class="context-tags">
                <span
                  v-for="kb in detail.creator_context.knowledge_bases"
                  :key="kb"
                  class="mini-tag soft"
                >
                  {{ kb }}
                </span>
                <span v-if="!detail.creator_context.knowledge_bases.length" class="muted-cell">
                  无
                </span>
              </div>
            </div>
          </section>
        </div>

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
          <div class="block-head">
            <div>
              <p class="eyebrow">Timeline</p>
              <h3>消息时间线</h3>
            </div>
            <span class="badge badge-soft">{{ messages.length }} 条</span>
          </div>
          <div v-if="messagesLoading" class="table-loading">正在加载消息…</div>
          <div v-else-if="!messages.length" class="muted-cell">暂无消息。</div>
          <div v-else class="ticket-timeline">
            <article
              v-for="message in messages"
              :key="message.id"
              :class="['timeline-item', { internal: message.internal }]"
            >
              <UserAvatar
                :name="message.sender_name"
                :avatar-key="message.sender_avatar_key"
                size="xs"
              />
              <div class="timeline-main">
                <div class="timeline-meta">
                  <strong>{{ message.sender_name }}</strong>
                  <span v-if="message.internal" class="internal-pill">内部备注</span>
                  <span>{{ formatTime(message.created_at) }}</span>
                </div>
                <div class="timeline-body">{{ message.body }}</div>
                <div v-if="message.attachments.length" class="attachment-list">
                  <span v-for="file in message.attachments" :key="file.id" class="attachment-pill">
                    <AppIcon name="file" :size="13" />
                    {{ file.file_name }}
                  </span>
                </div>
              </div>
            </article>
          </div>
        </section>

        <section v-if="detail.related_tickets.length" class="detail-block">
          <p class="eyebrow">Related</p>
          <h3>同一用户的其他工单</h3>
          <div class="related-list">
            <button
              v-for="item in detail.related_tickets"
              :key="item.id"
              type="button"
              class="related-item"
              @click="openTicket(item.id)"
            >
              <span>#{{ item.id }} {{ item.subject }}</span>
              <span :class="['status-pill', statusClass(item.status)]">{{
                item.status_label
              }}</span>
            </button>
          </div>
        </section>

        <section v-if="canAddMessage" class="reply-box">
          <div class="reply-head">
            <h3>{{ canReply ? '回复工单' : '补充说明' }}</h3>
            <label v-if="canViewInternal" class="switch-label">
              <input v-model="replyInternal" type="checkbox" />
              内部备注（仅客服与管理员可见）
            </label>
          </div>
          <textarea
            v-model="replyBody"
            rows="4"
            maxlength="2000"
            :placeholder="
              replyInternal
                ? '记录排查过程或交接信息，用户不可见…'
                : '回复用户，说明处理进度或解决方案…'
            "
          />
          <div class="reply-actions">
            <AppButton
              v-if="canCancel"
              size="sm"
              variant="ghost"
              :disabled="actionPending"
              @click="cancelTicket"
            >
              取消工单
            </AppButton>
            <span class="reply-actions-gap" />
            <AppButton
              size="sm"
              variant="danger"
              :disabled="actionPending || !canClose"
              @click="closeTicket"
            >
              关闭工单
            </AppButton>
            <AppButton size="sm" variant="primary" :loading="actionPending" @click="sendReply">
              {{ replyInternal ? '保存备注' : '发送回复' }}
            </AppButton>
          </div>
        </section>
        <div v-else class="closed-note">
          <AppIcon name="lock" :size="15" />
          工单已{{ detail.status === 'closed' ? '关闭' : '取消' }}，不可继续回复。
        </div>
      </template>
    </AppDrawer>

    <AppDialog
      :open="createOpen"
      title="新建工单"
      subtitle="人工创建不会与已有自动工单合并"
      @close="createOpen = false"
    >
      <form class="form-stack" @submit.prevent="submitCreate">
        <label class="field">
          <span>工单标题</span>
          <input v-model="createForm.subject" maxlength="120" placeholder="一句话概括问题" />
        </label>
        <label class="field">
          <span>问题描述</span>
          <textarea
            v-model="createForm.question"
            rows="5"
            maxlength="2000"
            placeholder="补充现象、影响范围和已尝试的操作…"
          />
        </label>
        <div class="form-grid-2">
          <label class="field">
            <span>关联知识库</span>
            <select v-model="createForm.knowledge_base_id">
              <option value="">不关联</option>
              <option v-for="kb in auth.knowledgeBases" :key="kb.id" :value="kb.id">
                {{ kb.name }}
              </option>
            </select>
          </label>
          <label class="field">
            <span>检索范围说明</span>
            <input
              v-model="createForm.scope_text"
              maxlength="200"
              placeholder="例如：已检索 3 个知识库"
            />
          </label>
        </div>
      </form>
      <template #footer>
        <button type="button" class="btn btn-ghost btn-md" @click="createOpen = false">取消</button>
        <AppButton variant="primary" :loading="createPending" @click="submitCreate">
          创建工单
        </AppButton>
      </template>
    </AppDialog>
  </div>
</template>
