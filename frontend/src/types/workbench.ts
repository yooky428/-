import type { AvatarValue } from '@/types/auth'

export type QaOutcome = 'answer' | 'weak' | 'refusal' | 'escalated'
export type TicketStatus = 'pending' | 'replied' | 'closed' | 'cancelled'
export type TicketSource = 'auto' | 'manual'
export type FeedbackRating = 'up' | 'down'

export interface Citation {
  id: number | null
  index?: number
  document_id: number | null
  doc_title: string
  knowledge_base_id: number | null
  knowledge_base_name: string
  section_title: string
  page: number | null
  snippet: string
  doc_version: string
  owner_name: string
  doc_status_at_capture: string
  doc_updated_at: string | null
  captured_at?: string
  doc_status_display?: string
  knowledge_base_status_display?: string
}

export interface FeedbackItem {
  id: number
  rating: FeedbackRating
  reason: string
  created_at: string
  updated_at: string
}

export interface QaThread {
  id: number
  title: string
  pinned: boolean
  last_message_at: string | null
  created_at: string
  updated_at: string
  message_count: number
}

export interface QaMessage {
  id: number
  thread_id: number
  message_role: 'user' | 'assistant'
  message_type: string
  content: string
  request_id: string | null
  created_at: string
  run_id: number | null
  outcome: QaOutcome | null
  stopped: boolean
  citations: Citation[]
  ticket_id: number | null
  ticket_status?: TicketStatus
  classification: string | null
  feedback: FeedbackItem | null
}

export interface QaSuggestion {
  question: string
  knowledge_base_name: string
}

export interface AskEventStatus {
  stage: string
  label: string
}

export interface AskEventFinal {
  run_id: number
  request_id: string
  thread_id: number
  outcome: QaOutcome
  answer_text: string
  stopped: boolean
  citations: Citation[]
  ticket_id: number | null
  history_id: number
  classification: string | null
}

export interface Ticket {
  id: number
  subject: string
  question: string
  status: TicketStatus
  status_label: string
  source: TicketSource
  source_label: string
  creator_user_id: number
  creator_name: string
  creator_avatar_key: AvatarValue | null
  knowledge_base_id: number | null
  knowledge_base_name: string
  qa_run_id: number | null
  reason: string
  scope_text: string
  created_at: string
  updated_at: string
  last_message_preview: string
  last_message_at: string
  has_unread_notification: boolean
  closed_at?: string | null
  cancelled_at?: string | null
}

export interface TicketPermissions {
  can_reply: boolean
  can_close: boolean
  can_cancel: boolean
  can_add_message: boolean
  can_add_attachment: boolean
  can_view_internal: boolean
}

export interface TicketMessage {
  id: number
  ticket_id: number
  qa_run_id: number | null
  sender_user_id: number | null
  sender_name: string
  sender_avatar_key: AvatarValue | null
  sender_roles: string[]
  body: string
  internal: boolean
  created_at: string
  attachments: {
    id: number
    file_name: string
    file_size_bytes: number | null
    content_type: string | null
    has_file: boolean
  }[]
}

export interface TicketDetail extends Ticket {
  creator: {
    id: number
    name: string
    email: string
    phone: string | null
    avatar_key: AvatarValue | null
    status: string
    roles: string[]
  } | null
  creator_context: { roles: string[]; knowledge_bases: string[] } | null
  citations: Citation[]
  related_tickets: Ticket[]
  permissions: TicketPermissions
  message_count: number
}

export interface NotificationItem {
  id: number
  ticket_id: number | null
  event_type: string
  event_label: string
  ticket_subject: string
  ticket_status: TicketStatus | null
  read_at: string | null
  created_at: string
}

export interface HistoryItem {
  run_id: number
  question: string
  clarification: string
  context_question: string
  classification: string | null
  outcome: QaOutcome
  answer_preview: string
  answer_text: string
  latency_ms: number | null
  created_at: string
  hidden: boolean
  hidden_reason: string | null
  user: { id: number; name: string; avatar_key?: AvatarValue | null }
  feedback: FeedbackItem | null
  citation_count: number
  ticket: { id: number; status: TicketStatus; subject: string } | null
}

export interface HistoryDetail extends HistoryItem {
  answer_payload: Record<string, unknown> | null
  workflow: Record<string, unknown>
  citations: Citation[]
}

export interface HomeKnowledgeBase {
  id: number
  name: string
  description: string
  color: string
  document_count: number
}

export interface HomeSummary {
  role_views: string[]
  role_labels: string[]
  knowledge_scope: HomeKnowledgeBase[]
  ticket_summary: {
    total: number
    pending: number
    replied: number
    closed: number
    cancelled: number
  }
  ticket_dynamics?: Ticket[]
  recent_runs: HistoryItem[]
  quick_questions: string[]
  document_health?: {
    total: number
    ready: number
    parsing: number
    failed: number
  }
  feedback_summary?: {
    total: number
    up: number
    down: number
    up_rate: number
  }
  account_summary?: {
    total: number
    active: number
    disabled: number
    role_counts: Record<string, number>
  }
}
