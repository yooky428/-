<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { errorMessage, streamSse } from '@/api'
import { workbenchApi } from '@/api/workbench'
import AppButton from '@/components/ui/AppButton.vue'
import AppDrawer from '@/components/ui/AppDrawer.vue'
import AppIcon from '@/components/ui/AppIcon.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import UserAvatar from '@/components/ui/UserAvatar.vue'
import type { SseEvent } from '@/api/sse'
import { useAuthStore } from '@/stores/auth'
import { useToastStore } from '@/stores/toasts'
import type {
  AskEventFinal,
  AskEventStatus,
  Citation,
  FeedbackRating,
  QaMessage,
  QaOutcome,
  QaThread,
  QaSuggestion,
} from '@/types/workbench'

const auth = useAuthStore()
const toasts = useToastStore()
const route = useRoute()
const router = useRouter()

const threads = ref<QaThread[]>([])
const currentThreadId = ref<number | null>(null)
const messages = ref<QaMessage[]>([])
const suggestions = ref<QaSuggestion[]>([])
const input = ref('')
const sessionsOpen = ref(false)
const loadingThreads = ref(false)
const loadingMessages = ref(false)
const isStreaming = ref(false)
const streamStage = ref('')
const streamAnswer = ref('')
const streamCitations = ref<Citation[]>([])
const streamRequestId = ref<string | null>(null)
const createdTicketId = ref<number | null>(null)
const editingThreadId = ref<number | null>(null)
const editingTitle = ref('')
const feedbackTarget = ref<number | null>(null)
const feedbackReason = ref('')
const selectedCitation = ref<Citation | null>(null)
const chatScroll = ref<HTMLElement | null>(null)
const composer = ref<HTMLTextAreaElement | null>(null)
let streamAbort: AbortController | null = null
let initialSelectDone = false

const currentThread = computed(
  () => threads.value.find((thread) => thread.id === currentThreadId.value) ?? null,
)
const scopeNames = computed(() => auth.knowledgeBases.map((kb) => kb.name))
const canStream = computed(() => !isStreaming.value)
const greeting = computed(() =>
  auth.user?.name ? `${auth.user.name}，今天想了解什么？` : '今天想了解什么？',
)

function formatTime(value: string | null): string {
  if (!value) return ''
  const date = new Date(value.endsWith('Z') ? value : `${value}Z`)
  const diff = Date.now() - date.getTime()
  if (diff < 60_000) return '刚刚'
  if (diff < 3_600_000) return `${Math.floor(diff / 60_000)} 分钟前`
  if (diff < 86_400_000) return `${Math.floor(diff / 3_600_000)} 小时前`
  return new Intl.DateTimeFormat('zh-CN', { month: '2-digit', day: '2-digit' }).format(date)
}

function outcomeLabel(outcome: QaOutcome | null): string {
  if (outcome === 'refusal') return '无依据拒答'
  if (outcome === 'weak') return '弱证据'
  if (outcome === 'escalated') return '已转人工'
  return '有据回答'
}

function outcomeClass(outcome: QaOutcome | null): string {
  if (outcome === 'refusal') return 'danger'
  if (outcome === 'weak') return 'warning'
  return 'success'
}

function scrollToBottom(): void {
  void nextTick(() => {
    if (chatScroll.value) chatScroll.value.scrollTop = chatScroll.value.scrollHeight
  })
}

watch([messages, streamAnswer, streamStage], scrollToBottom, { deep: true })

async function loadThreads(): Promise<void> {
  loadingThreads.value = true
  try {
    const page = await workbenchApi.qaThreads()
    threads.value = page.items
    if (!initialSelectDone) {
      initialSelectDone = true
      if (!route.query.q && page.items[0]) {
        await selectThread(page.items[0].id, true)
      }
    } else if (
      currentThreadId.value &&
      !page.items.some((thread) => thread.id === currentThreadId.value)
    ) {
      currentThreadId.value = null
      messages.value = []
    }
  } catch (error) {
    toasts.error(errorMessage(error, '会话列表加载失败'))
  } finally {
    loadingThreads.value = false
  }
}

async function loadMessages(threadId: number): Promise<void> {
  loadingMessages.value = true
  try {
    const page = await workbenchApi.threadMessages(threadId)
    messages.value = page.items
    scrollToBottom()
  } catch (error) {
    toasts.error(errorMessage(error, '会话消息加载失败'))
  } finally {
    loadingMessages.value = false
  }
}

async function selectThread(threadId: number, force = false): Promise<void> {
  if (isStreaming.value && !force) {
    toasts.push('回答生成中，暂不能切换会话')
    return
  }
  currentThreadId.value = threadId
  sessionsOpen.value = false
  await loadMessages(threadId)
}

async function newSession(): Promise<void> {
  if (isStreaming.value) {
    toasts.push('回答生成中，请先停止生成')
    return
  }
  currentThreadId.value = null
  messages.value = []
  sessionsOpen.value = false
  createdTicketId.value = null
  await nextTick()
  composer.value?.focus()
}

async function togglePin(thread: QaThread): Promise<void> {
  try {
    await workbenchApi.updateThread(thread.id, { pinned: !thread.pinned })
    await loadThreads()
  } catch (error) {
    toasts.error(errorMessage(error, '置顶操作失败'))
  }
}

function startRename(thread: QaThread): void {
  editingThreadId.value = thread.id
  editingTitle.value = thread.title
}

async function saveRename(): Promise<void> {
  const threadId = editingThreadId.value
  const title = editingTitle.value.trim()
  if (!threadId || !title) return
  try {
    await workbenchApi.updateThread(threadId, { title })
    editingThreadId.value = null
    await loadThreads()
    toasts.success('会话已重命名')
  } catch (error) {
    toasts.error(errorMessage(error, '重命名失败'))
  }
}

async function removeThread(thread: QaThread): Promise<void> {
  if (isStreaming.value) {
    toasts.push('回答生成中，暂不能删除会话')
    return
  }
  if (!window.confirm(`删除会话“${thread.title}”？历史记录仍会保留。`)) return
  try {
    await workbenchApi.deleteThread(thread.id)
    if (currentThreadId.value === thread.id) {
      currentThreadId.value = null
      messages.value = []
      createdTicketId.value = null
    }
    await loadThreads()
    toasts.success('会话已删除')
  } catch (error) {
    toasts.error(errorMessage(error, '删除会话失败'))
  }
}

function upsertCitation(data: Citation): void {
  const index = streamCitations.value.findIndex(
    (item) => item.index === data.index || item.section_title === data.section_title,
  )
  if (index >= 0) streamCitations.value[index] = data
  else streamCitations.value = [...streamCitations.value, data]
}

function resetStreamState(): void {
  streamStage.value = ''
  streamAnswer.value = ''
  streamCitations.value = []
  streamRequestId.value = null
}

function afterFinal(final: AskEventFinal): void {
  if (final.thread_id) currentThreadId.value = final.thread_id
  if (final.ticket_id) {
    createdTicketId.value = final.ticket_id
    toasts.success(
      final.outcome === 'refusal' ? '已自动转交人工，可在工单中心跟进' : '已创建人工工单',
    )
  }
  // 先本地呈现最终回答，随后 finally 中再用服务端消息校正。
  messages.value = [
    ...messages.value,
    {
      id: -Date.now(),
      thread_id: final.thread_id,
      message_role: 'assistant',
      message_type: 'answer',
      content: final.answer_text,
      request_id: final.request_id,
      created_at: new Date().toISOString(),
      run_id: final.run_id,
      outcome: final.outcome,
      stopped: final.stopped,
      citations: final.citations,
      ticket_id: final.ticket_id,
      classification: final.classification,
      feedback: null,
    },
  ]
  isStreaming.value = false
  resetStreamState()
  scrollToBottom()
}

function handleEvent(event: SseEvent): void {
  const data = event.data as Record<string, unknown>
  switch (event.event) {
    case 'run_started':
      streamRequestId.value = String(data.request_id ?? '')
      if (typeof data.thread_id === 'number') currentThreadId.value = data.thread_id
      break
    case 'status': {
      const status = data as unknown as AskEventStatus
      streamStage.value = status.label
      break
    }
    case 'token':
      if (typeof data.delta === 'string') streamAnswer.value += data.delta
      break
    case 'citation':
      upsertCitation(data as unknown as Citation)
      break
    case 'ticket':
      if (typeof data.ticket_id === 'number') createdTicketId.value = data.ticket_id
      break
    case 'error':
      toasts.error(typeof data.message === 'string' ? data.message : '回答生成失败')
      break
    case 'final':
      afterFinal(data as unknown as AskEventFinal)
      break
    case 'done':
      if (streamRequestId.value) isStreaming.value = false
      break
  }
}

function buildLocalUserMessage(question: string): QaMessage {
  return {
    id: -Date.now() - 1,
    thread_id: currentThreadId.value ?? 0,
    message_role: 'user',
    message_type: 'text',
    content: question,
    request_id: null,
    created_at: new Date().toISOString(),
    run_id: null,
    outcome: null,
    stopped: false,
    citations: [],
    ticket_id: null,
    classification: null,
    feedback: null,
  }
}

async function runStream(
  path: string,
  body: unknown,
  question: string,
  options: { addUserMessage: boolean },
): Promise<void> {
  if (isStreaming.value) return
  isStreaming.value = true
  resetStreamState()
  streamStage.value = '正在理解问题…'
  createdTicketId.value = null
  if (options.addUserMessage) {
    messages.value = [...messages.value, buildLocalUserMessage(question)]
  }
  scrollToBottom()
  const controller = new AbortController()
  streamAbort = controller
  try {
    await streamSse(path, {
      body,
      signal: controller.signal,
      onEvent: handleEvent,
    })
  } catch (error) {
    if (!controller.signal.aborted) {
      toasts.error(errorMessage(error, '问答请求失败，请稍后重试'))
    }
  } finally {
    isStreaming.value = false
    streamAbort = null
    if (currentThreadId.value) {
      await loadThreads()
      await loadMessages(currentThreadId.value)
    }
    resetStreamState()
  }
}

async function send(prefill?: string): Promise<void> {
  const question = (prefill ?? input.value).trim()
  if (!question) {
    toasts.push('请输入问题后再发送')
    return
  }
  if (isStreaming.value) {
    toasts.push('当前回答尚未结束')
    return
  }
  input.value = ''
  await runStream(
    '/qa/ask',
    {
      question,
      thread_id: currentThreadId.value,
      use_context: true,
    },
    question,
    { addUserMessage: true },
  )
}

async function regenerate(message: QaMessage): Promise<void> {
  if (!message.run_id) return
  if (isStreaming.value) return
  await runStream(`/qa/runs/${message.run_id}/regenerate`, { use_context: true }, '', {
    addUserMessage: false,
  })
}

async function stopGenerating(): Promise<void> {
  if (!streamRequestId.value) return
  try {
    await workbenchApi.stopRequest(streamRequestId.value)
    streamStage.value = '正在停止生成…'
  } catch (error) {
    toasts.error(errorMessage(error, '停止生成失败'))
  }
}

function onComposerKeydown(event: KeyboardEvent): void {
  if (event.key !== 'Enter' || event.shiftKey || event.isComposing) return
  event.preventDefault()
  void send()
}

async function copyMessage(content: string): Promise<void> {
  try {
    await navigator.clipboard.writeText(content)
    toasts.success('已复制回答')
  } catch {
    toasts.error('复制失败，请手动选择文本')
  }
}

async function applyFeedback(message: QaMessage, rating: FeedbackRating): Promise<void> {
  if (!message.run_id) return
  try {
    if (message.feedback?.rating === rating) {
      await workbenchApi.deleteFeedback(message.run_id)
      message.feedback = null
      toasts.push('已撤销反馈')
      return
    }
    if (rating === 'down' && feedbackTarget.value !== message.id) {
      feedbackTarget.value = message.id
      feedbackReason.value = message.feedback?.reason ?? ''
      return
    }
    const result = await workbenchApi.feedback(
      message.run_id,
      rating,
      rating === 'down' ? feedbackReason.value.trim() : '',
    )
    message.feedback = result
    feedbackTarget.value = null
    feedbackReason.value = ''
    toasts.success('反馈已记录')
  } catch (error) {
    toasts.error(errorMessage(error, '反馈提交失败'))
  }
}

function questionOf(message: QaMessage): string {
  const index = messages.value.findIndex((item) => item.id === message.id)
  for (let cursor = index - 1; cursor >= 0; cursor -= 1) {
    const item = messages.value[cursor]
    if (item?.message_role === 'user') return item.content
  }
  return message.classification ? `关于${message.classification}的问题` : '问答转人工'
}

async function transferToHuman(message?: QaMessage): Promise<void> {
  const question = message ? questionOf(message) : input.value.trim()
  if (!question) {
    toasts.push('请先输入问题或选择一条回答')
    return
  }
  try {
    const ticket = await workbenchApi.createTicket({
      subject: question.slice(0, 80),
      question,
      knowledge_base_id: message?.citations?.[0]?.knowledge_base_id ?? null,
      qa_run_id: message?.run_id ?? null,
      reason: 'manual',
    })
    if (message) message.ticket_id = ticket.id
    createdTicketId.value = ticket.id
    toasts.success(`工单 #${ticket.id} 已创建`)
  } catch (error) {
    toasts.error(errorMessage(error, '创建工单失败'))
  }
}

function applySuggestion(question: string): void {
  input.value = question
  void send(question)
}

function resetFeedback(): void {
  feedbackTarget.value = null
  feedbackReason.value = ''
}

async function bootstrap(): Promise<void> {
  await Promise.all([loadThreads(), loadSuggestions()])
  const q = typeof route.query.q === 'string' ? route.query.q.trim() : ''
  if (q) {
    await router.replace({ path: '/qa' })
    await send(q)
  }
}

async function loadSuggestions(): Promise<void> {
  try {
    const page = await workbenchApi.suggestions()
    suggestions.value = page.items
  } catch {
    suggestions.value = []
  }
}

onMounted(() => {
  void bootstrap()
})

onBeforeUnmount(() => {
  streamAbort?.abort()
})
</script>

<template>
  <div class="qa-layout">
    <section class="card chat-panel">
      <header class="chat-head">
        <div class="chat-head-main">
          <span class="assistant-orb">
            <AppIcon name="spark" :size="20" />
          </span>
          <div>
            <div class="chat-title-row">
              <h2>{{ currentThread?.title || '知航助手' }}</h2>
              <span class="beta-pill">Beta</span>
            </div>
            <p>基于可访问知识库检索，并给出可追溯的引用</p>
          </div>
        </div>
        <div class="chat-head-actions">
          <button
            type="button"
            class="btn btn-ghost btn-sm"
            :aria-expanded="sessionsOpen"
            @click="sessionsOpen = !sessionsOpen"
          >
            <AppIcon name="history" :size="15" />
            会话
            <span v-if="threads.length" class="session-count">{{ threads.length }}</span>
          </button>
          <button
            type="button"
            class="btn btn-secondary btn-sm"
            :disabled="isStreaming"
            @click="newSession"
          >
            <AppIcon name="plus" :size="15" />
            新会话
          </button>
        </div>
      </header>

      <div v-if="sessionsOpen" class="qa-sessions">
        <div class="qa-sessions-head">
          <span>最近会话</span>
          <button type="button" class="text-btn" :disabled="loadingThreads" @click="loadThreads">
            <AppIcon name="refresh" :size="13" />
            刷新
          </button>
        </div>
        <div v-if="loadingThreads" class="qa-sessions-empty">正在加载…</div>
        <div v-else-if="!threads.length" class="qa-sessions-empty">
          还没有会话，发送第一条问题即可创建。
        </div>
        <div v-else class="qa-session-list">
          <div
            v-for="thread in threads"
            :key="thread.id"
            :class="['qa-session-row', { active: thread.id === currentThreadId }]"
          >
            <button type="button" class="qa-session-main" @click="selectThread(thread.id)">
              <span class="qa-session-title">
                <AppIcon v-if="thread.pinned" name="pin" :size="12" />
                <template v-if="editingThreadId === thread.id">
                  <input
                    v-model="editingTitle"
                    class="qa-session-rename"
                    maxlength="40"
                    @click.stop
                    @keydown.enter.stop.prevent="saveRename"
                    @keydown.esc.stop="editingThreadId = null"
                  />
                </template>
                <template v-else>{{ thread.title }}</template>
              </span>
              <span class="qa-session-meta">
                {{ thread.message_count }} 条消息 · {{ formatTime(thread.updated_at) }}
              </span>
            </button>
            <div class="qa-session-actions">
              <template v-if="editingThreadId === thread.id">
                <button type="button" class="icon-btn tiny" title="保存" @click="saveRename">
                  <AppIcon name="check" :size="13" />
                </button>
              </template>
              <template v-else>
                <button
                  type="button"
                  class="icon-btn tiny"
                  :title="thread.pinned ? '取消置顶' : '置顶会话'"
                  @click="togglePin(thread)"
                >
                  <AppIcon name="pin" :size="13" />
                </button>
                <button
                  type="button"
                  class="icon-btn tiny"
                  title="重命名"
                  @click="startRename(thread)"
                >
                  <AppIcon name="edit" :size="13" />
                </button>
              </template>
              <button
                type="button"
                class="icon-btn tiny danger-text"
                title="删除会话"
                @click="removeThread(thread)"
              >
                <AppIcon name="trash" :size="13" />
              </button>
            </div>
          </div>
        </div>
      </div>

      <div class="scope-strip">
        <span class="scope-label">检索范围</span>
        <template v-if="scopeNames.length">
          <span v-for="name in scopeNames" :key="name" class="kb-chip">{{ name }}</span>
        </template>
        <span v-else class="kb-chip muted">暂无授权知识库</span>
        <span class="scope-note">跨库检索 · 自动标注来源</span>
      </div>

      <div ref="chatScroll" class="chat-scroll chat-scroll-messages">
        <div v-if="loadingMessages" class="chat-loading">正在加载会话…</div>
        <div v-else-if="!messages.length && !isStreaming" class="chat-welcome">
          <span class="assistant-orb welcome-orb"><AppIcon name="spark" :size="24" /></span>
          <p class="eyebrow indigo">Knowledge-grounded</p>
          <h3>{{ greeting }}</h3>
          <p class="chat-welcome-sub">
            我会只依据你有权限访问的文档回答，并附上章节、页码和原文片段。证据不足时明确拒答并转人工。
          </p>
          <div v-if="suggestions.length" class="welcome-suggestions">
            <button
              v-for="item in suggestions.slice(0, 4)"
              :key="item.question"
              type="button"
              class="welcome-question"
              @click="applySuggestion(item.question)"
            >
              <span class="welcome-question-icon"><AppIcon name="arrowRight" :size="14" /></span>
              <span>
                <strong>{{ item.question }}</strong>
                <small v-if="item.knowledge_base_name">{{ item.knowledge_base_name }}</small>
              </span>
            </button>
          </div>
          <div v-else class="welcome-suggestions muted">暂无推荐问题，直接在下方输入即可。</div>
        </div>

        <div v-else class="message-list">
          <template v-for="message in messages" :key="message.id">
            <div v-if="message.message_role === 'user'" class="msg-row user">
              <div class="msg-bubble user-bubble">{{ message.content }}</div>
              <UserAvatar
                :name="auth.user?.name ?? '我'"
                :avatar-key="auth.user?.avatar_key"
                size="sm"
              />
            </div>
            <div v-else class="msg-row assistant">
              <span class="msg-avatar assistant-avatar"><AppIcon name="spark" :size="16" /></span>
              <div class="msg-main">
                <div class="msg-meta">
                  <strong>知航助手</strong>
                  <span class="outcome-pill" :class="outcomeClass(message.outcome)">
                    {{ outcomeLabel(message.outcome) }}
                  </span>
                  <span v-if="message.stopped" class="outcome-pill warning">已停止</span>
                  <span>{{ formatTime(message.created_at) }}</span>
                </div>
                <div class="msg-bubble assistant-bubble">
                  <div class="answer-text">{{ message.content }}</div>
                </div>

                <div v-if="message.citations?.length" class="citation-list">
                  <button
                    v-for="citation in message.citations"
                    :key="`${citation.id}-${citation.section_title}`"
                    type="button"
                    class="citation-card"
                    @click="selectedCitation = citation"
                  >
                    <span class="citation-index">{{ citation.index ?? 1 }}</span>
                    <span class="citation-main">
                      <strong>{{ citation.doc_title }}</strong>
                      <span
                        >{{ citation.section_title
                        }}<template v-if="citation.page">
                          · 第 {{ citation.page }} 页</template
                        ></span
                      >
                    </span>
                    <AppIcon name="chevronRight" :size="13" />
                  </button>
                </div>

                <div v-if="message.ticket_id" class="msg-ticket">
                  <AppIcon name="ticket" :size="14" />
                  已关联工单
                  <RouterLink :to="`/tickets?ticket=${message.ticket_id}`"
                    >#{{ message.ticket_id }}</RouterLink
                  >
                </div>

                <div class="msg-actions">
                  <template v-if="message.run_id">
                    <button
                      type="button"
                      class="msg-action"
                      :class="{ active: message.feedback?.rating === 'up' }"
                      title="有帮助"
                      @click="applyFeedback(message, 'up')"
                    >
                      <AppIcon name="thumbUp" :size="14" />
                      <span>有帮助</span>
                    </button>
                    <button
                      type="button"
                      class="msg-action"
                      :class="{ active: message.feedback?.rating === 'down' }"
                      title="没帮助"
                      @click="applyFeedback(message, 'down')"
                    >
                      <AppIcon name="thumbDown" :size="14" />
                      <span>没帮助</span>
                    </button>
                    <button type="button" class="msg-action" @click="regenerate(message)">
                      <AppIcon name="refresh" :size="13" />
                      <span>重新生成</span>
                    </button>
                  </template>
                  <button type="button" class="msg-action" @click="copyMessage(message.content)">
                    <AppIcon name="copy" :size="13" />
                    <span>复制</span>
                  </button>
                  <button
                    v-if="!message.ticket_id"
                    type="button"
                    class="msg-action"
                    @click="transferToHuman(message)"
                  >
                    <AppIcon name="ticket" :size="13" />
                    <span>转人工</span>
                  </button>
                </div>

                <div v-if="feedbackTarget === message.id" class="feedback-box">
                  <label>
                    <span>补充说明（可选）</span>
                    <input
                      v-model="feedbackReason"
                      maxlength="120"
                      placeholder="哪里不够好？例如缺少步骤或引用不相关"
                    />
                  </label>
                  <div class="feedback-actions">
                    <button type="button" class="text-btn" @click="resetFeedback">取消</button>
                    <AppButton size="sm" variant="primary" @click="applyFeedback(message, 'down')">
                      提交反馈
                    </AppButton>
                  </div>
                </div>
              </div>
            </div>
          </template>

          <div v-if="isStreaming" class="msg-row assistant">
            <span class="msg-avatar assistant-avatar streaming-avatar"
              ><AppIcon name="spark" :size="16"
            /></span>
            <div class="msg-main">
              <div class="msg-meta">
                <strong>知航助手</strong>
                <span class="stream-status"
                  ><span class="pulse-dot" />{{ streamStage || '正在生成…' }}</span
                >
              </div>
              <div class="msg-bubble assistant-bubble streaming-bubble">
                <div v-if="streamAnswer" class="answer-text">
                  {{ streamAnswer }}<span class="stream-caret" />
                </div>
                <div v-else class="typing-dots" aria-label="正在生成"><i /><i /><i /></div>
              </div>
              <div v-if="streamCitations.length" class="citation-list">
                <button
                  v-for="citation in streamCitations"
                  :key="`${citation.index}-${citation.section_title}`"
                  type="button"
                  class="citation-card"
                  @click="selectedCitation = citation"
                >
                  <span class="citation-index">{{ citation.index ?? 1 }}</span>
                  <span class="citation-main">
                    <strong>{{ citation.doc_title }}</strong>
                    <span>{{ citation.section_title }}</span>
                  </span>
                </button>
              </div>
              <div class="msg-actions">
                <button type="button" class="msg-action danger-text" @click="stopGenerating">
                  <AppIcon name="close" :size="13" />
                  <span>停止生成</span>
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div class="composer-wrap">
        <div v-if="createdTicketId" class="composer-ticket">
          <span><AppIcon name="ticket" :size="14" /> 已创建工单 #{{ createdTicketId }}</span>
          <RouterLink :to="`/tickets?ticket=${createdTicketId}`" class="text-btn">
            去工单中心
            <AppIcon name="arrowRight" :size="13" />
          </RouterLink>
        </div>
        <form class="composer" @submit.prevent="send()">
          <textarea
            ref="composer"
            v-model="input"
            rows="2"
            maxlength="2000"
            :placeholder="
              isStreaming
                ? '正在生成回答，可先停止生成…'
                : '输入问题，例如：测试环境部署失败怎么排查？'
            "
            aria-label="输入问题"
            :disabled="isStreaming"
            @keydown="onComposerKeydown"
          />
          <div class="composer-actions">
            <button
              type="button"
              class="btn btn-ghost btn-sm"
              :disabled="isStreaming"
              @click="transferToHuman()"
            >
              <AppIcon name="ticket" :size="15" />
              转人工
            </button>
            <div class="composer-right">
              <span v-if="input.length > 1800" class="composer-count">{{ input.length }}/2000</span>
              <button
                v-if="isStreaming"
                type="button"
                class="btn btn-danger btn-icon"
                aria-label="停止生成"
                title="停止生成"
                @click="stopGenerating"
              >
                <AppIcon name="stop" :size="16" />
              </button>
              <button
                v-else
                type="submit"
                class="btn btn-primary btn-icon"
                :disabled="!canStream || !input.trim()"
                aria-label="发送"
              >
                <AppIcon name="send" :size="16" />
              </button>
            </div>
          </div>
        </form>
        <div class="composer-foot">
          <span>Enter 发送 · Shift + Enter 换行</span>
          <span>回答附原文引用；无依据时明确拒答并自动转工单</span>
        </div>
      </div>
    </section>

    <aside class="qa-rail">
      <section class="card rail-card">
        <div class="rail-head">
          <h3>可访问知识库</h3>
          <span class="rail-count">{{ auth.knowledgeBases.length }}</span>
        </div>
        <ul v-if="auth.knowledgeBases.length" class="rail-list">
          <li v-for="kb in auth.knowledgeBases" :key="kb.id">
            <span class="rail-dot" />
            <span>{{ kb.name }}</span>
            <small v-if="kb.can_manage">可管理</small>
          </li>
        </ul>
        <EmptyState
          v-else
          compact
          icon="layers"
          title="暂无知识库"
          description="授权后显示检索范围。"
        />
      </section>

      <section class="card rail-card">
        <div class="rail-head">
          <h3>推荐问题</h3>
          <span class="rail-count">{{ suggestions.length }}</span>
        </div>
        <div v-if="suggestions.length" class="rail-suggestions">
          <button
            v-for="item in suggestions"
            :key="item.question"
            type="button"
            class="rail-suggestion"
            @click="applySuggestion(item.question)"
          >
            <span>{{ item.question }}</span>
            <AppIcon name="arrowRight" :size="13" />
          </button>
        </div>
        <EmptyState
          v-else
          compact
          icon="spark"
          title="暂无推荐"
          description="高频问题将在这里出现。"
        />
      </section>

      <section class="card rail-card rail-tip">
        <span class="rail-tip-icon">
          <AppIcon name="shield" :size="18" />
        </span>
        <h3>回答规则</h3>
        <ul>
          <li>只依据检索到的文档片段回答</li>
          <li>证据不足时明确拒答，不编造步骤</li>
          <li>范围内无证据会自动创建工单</li>
          <li>每个回答都保留引用快照</li>
        </ul>
      </section>
    </aside>

    <AppDrawer
      :open="Boolean(selectedCitation)"
      title="引用快照"
      :subtitle="
        selectedCitation ? `${selectedCitation.doc_title} · ${selectedCitation.section_title}` : ''
      "
      @close="selectedCitation = null"
    >
      <template v-if="selectedCitation">
        <div class="detail-meta-grid">
          <div>
            <span>知识库</span><strong>{{ selectedCitation.knowledge_base_name }}</strong>
          </div>
          <div>
            <span>文档版本</span><strong>{{ selectedCitation.doc_version }}</strong>
          </div>
          <div>
            <span>页码</span><strong>{{ selectedCitation.page ?? '—' }}</strong>
          </div>
          <div>
            <span>状态</span><strong>{{ selectedCitation.doc_status_display ?? '有效' }}</strong>
          </div>
        </div>
        <div class="citation-snippet">
          <p class="eyebrow">Snippet</p>
          <p>{{ selectedCitation.snippet }}</p>
        </div>
      </template>
    </AppDrawer>
  </div>
</template>
