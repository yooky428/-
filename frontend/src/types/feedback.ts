import type { AvatarValue } from '@/types/auth'
import type { Citation, FeedbackRating, QaOutcome, TicketStatus } from '@/types/workbench'

export interface FeedbackKnowledgeBase {
  id: number
  name: string
}

export interface FeedbackListItem {
  id: number
  user_id: number
  user_name: string
  user_avatar_key: AvatarValue | null
  qa_run_id: number
  rating: FeedbackRating
  rating_label: string
  reason: string
  question: string
  outcome: QaOutcome
  answer_preview: string
  knowledge_bases: FeedbackKnowledgeBase[]
  citation_count: number
  ticket_id: number | null
  created_at: string
  updated_at: string
}

export interface FeedbackTicket {
  id: number
  subject: string
  status: TicketStatus
  status_label: string
  knowledge_base_id: number | null
  knowledge_base_name: string
}

export interface FeedbackDetail extends FeedbackListItem {
  user: { id: number; name: string; avatar_key: AvatarValue | null }
  answer_text: string
  clarification: string
  citations: Citation[]
  ticket: FeedbackTicket | null
}

export interface FeedbackReasonStat {
  reason: string
  count: number
}

export interface FeedbackStats {
  total: number
  up: number
  down: number
  up_rate: number
  top_reasons: FeedbackReasonStat[]
}

export interface FeedbackListQuery {
  page?: number
  page_size?: number
  rating?: FeedbackRating | ''
  reason?: string
  outcome?: QaOutcome | ''
  q?: string
  created_from?: string
  created_to?: string
  user_id?: number
}

export type FeedbackStatsQuery = Omit<FeedbackListQuery, 'page' | 'page_size'>
