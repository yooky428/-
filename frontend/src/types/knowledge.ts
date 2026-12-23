import type { AvatarValue } from '@/types/auth'

export type KnowledgeBaseStatus = 'active' | 'recycled' | 'purged'
export type KnowledgeBaseScope = 'managed' | 'accessible'

export interface KnowledgeBase {
  id: number
  name: string
  description: string
  color: string
  status: KnowledgeBaseStatus
  created_by_user_id: number
  created_by_name: string
  deleted_by_user_id: number | null
  deleted_by_name: string | null
  deleted_at: string | null
  purge_at: string | null
  remaining_days: number | null
  document_count: number
  member_count: number
  is_admin: boolean
  can_manage: boolean
  created_at: string
  updated_at: string
}

export interface KnowledgeBaseMember {
  user_id: number
  name: string
  email: string
  avatar_key: AvatarValue | null
  status: string
  roles: string[]
  is_admin: boolean
  joined_at: string
}

export interface MemberCandidate {
  id: number
  name: string
  email: string
  avatar_key: AvatarValue | null
  status: string
  roles: string[]
}

export type DocumentStatus = 'pending' | 'parsing' | 'success' | 'failed'
export type DocumentType = 'PDF' | 'DOCX' | 'MD'
export type ProcessingJobStatus = 'queued' | 'running' | 'success' | 'failed'

export interface ProcessingJob {
  id: number
  document_id: number
  status: ProcessingJobStatus
  step: string
  attempt: number
  error: string | null
  started_at: string | null
  finished_at: string | null
  created_at: string
}

export interface DocumentItem {
  id: number
  knowledge_base_id: number
  knowledge_base_name: string
  title: string
  source: string
  doc_type: DocumentType
  version: string
  size_bytes: number
  page_count: number | null
  owner_user_id: number
  owner_name: string
  owner_avatar_key: AvatarValue | null
  created_by_user_id: number
  created_by_name: string
  created_by_avatar_key: AvatarValue | null
  status: DocumentStatus
  status_label: string
  error_message: string | null
  indexed_at: string | null
  is_updating: boolean
  created_at: string
  updated_at: string
  latest_job?: ProcessingJob | null
  sections_count?: number
}

export interface DocumentSection {
  id: number
  document_id: number
  title: string
  page_from: number | null
  page_to: number | null
  order_index: number
  content?: string
}

export interface DocumentSummary {
  total: number
  pending: number
  parsing: number
  success: number
  failed: number
}
