import { apiClient, getAccessToken } from '@/api/client'
import { ApiError } from '@/api/errors'
import type { PageData } from '@/types/api'
import type {
  DocumentItem,
  DocumentSection,
  DocumentStatus,
  DocumentSummary,
  DocumentType,
  KnowledgeBase,
  KnowledgeBaseMember,
  KnowledgeBaseScope,
  KnowledgeBaseStatus,
  MemberCandidate,
  ProcessingJob,
} from '@/types/knowledge'

export interface KnowledgeBaseListQuery {
  page?: number
  page_size?: number
  scope?: KnowledgeBaseScope
  status?: Extract<KnowledgeBaseStatus, 'active' | 'recycled'>
  q?: string
  deleted_by_me?: boolean
}

export interface DocumentListQuery {
  page?: number
  page_size?: number
  knowledge_base_id?: number
  status?: DocumentStatus | ''
  doc_type?: Lowercase<DocumentType> | ''
  owner_user_id?: number
  q?: string
  sort?: 'updated_at_desc' | 'created_at_desc' | 'title_asc'
}

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '/api/v1').replace(/\/$/, '')

export const knowledgeApi = {
  knowledgeBases(query: KnowledgeBaseListQuery = {}): Promise<PageData<KnowledgeBase>> {
    return apiClient.get<PageData<KnowledgeBase>>('/knowledge-bases', { query: { ...query } })
  },
  knowledgeBase(kbId: number): Promise<KnowledgeBase> {
    return apiClient.get<KnowledgeBase>(`/knowledge-bases/${kbId}`)
  },
  createKnowledgeBase(payload: {
    name: string
    description?: string
    color?: string
  }): Promise<KnowledgeBase> {
    return apiClient.post<KnowledgeBase>('/knowledge-bases', payload)
  },
  updateKnowledgeBase(
    kbId: number,
    payload: { name?: string; description?: string; color?: string },
  ): Promise<KnowledgeBase> {
    return apiClient.patch<KnowledgeBase>(`/knowledge-bases/${kbId}`, payload)
  },
  recycleKnowledgeBase(
    kbId: number,
    payload: { confirm_name: string; reason?: string },
  ): Promise<KnowledgeBase> {
    return apiClient.post<KnowledgeBase>(`/knowledge-bases/${kbId}/recycle`, payload)
  },
  restoreKnowledgeBase(kbId: number): Promise<KnowledgeBase> {
    return apiClient.post<KnowledgeBase>(`/knowledge-bases/${kbId}/restore`)
  },

  members(kbId: number, page = 1, pageSize = 100, q = ''): Promise<PageData<KnowledgeBaseMember>> {
    return apiClient.get<PageData<KnowledgeBaseMember>>(`/knowledge-bases/${kbId}/members`, {
      query: { page, page_size: pageSize, q },
    })
  },
  addMember(
    kbId: number,
    payload: { user_id: number; is_admin: boolean },
  ): Promise<KnowledgeBaseMember> {
    return apiClient.post<KnowledgeBaseMember>(`/knowledge-bases/${kbId}/members`, payload)
  },
  updateMember(kbId: number, userId: number, isAdmin: boolean): Promise<KnowledgeBaseMember> {
    return apiClient.patch<KnowledgeBaseMember>(`/knowledge-bases/${kbId}/members/${userId}`, {
      is_admin: isAdmin,
    })
  },
  removeMember(kbId: number, userId: number): Promise<{ deleted: boolean; user_id: number }> {
    return apiClient.delete(`/knowledge-bases/${kbId}/members/${userId}`)
  },
  memberCandidates(
    kbId: number,
    page = 1,
    pageSize = 50,
    q = '',
  ): Promise<PageData<MemberCandidate>> {
    return apiClient.get<PageData<MemberCandidate>>(`/knowledge-bases/${kbId}/member-candidates`, {
      query: { page, page_size: pageSize, q },
    })
  },

  documents(query: DocumentListQuery = {}): Promise<PageData<DocumentItem>> {
    return apiClient.get<PageData<DocumentItem>>('/documents', { query: { ...query } })
  },
  kbDocuments(kbId: number, query: DocumentListQuery = {}): Promise<PageData<DocumentItem>> {
    return apiClient.get<PageData<DocumentItem>>(`/knowledge-bases/${kbId}/documents`, {
      query: { ...query },
    })
  },
  documentSummary(knowledgeBaseId?: number): Promise<DocumentSummary> {
    return apiClient.get<DocumentSummary>('/documents/summary', {
      query: { knowledge_base_id: knowledgeBaseId },
    })
  },
  document(documentId: number): Promise<DocumentItem> {
    return apiClient.get<DocumentItem>(`/documents/${documentId}`)
  },
  updateDocument(
    documentId: number,
    payload: {
      title?: string
      source?: string
      version?: string
      owner_user_id?: number
    },
  ): Promise<DocumentItem> {
    return apiClient.patch<DocumentItem>(`/documents/${documentId}`, payload)
  },
  deleteDocument(documentId: number): Promise<{ deleted: boolean; document_id: number }> {
    return apiClient.delete(`/documents/${documentId}`)
  },
  uploadDocument(
    kbId: number,
    file: File,
    fields: { title?: string; source?: string; version?: string } = {},
  ): Promise<DocumentItem> {
    const form = new FormData()
    form.append('file', file)
    if (fields.title) form.append('title', fields.title)
    if (fields.source) form.append('source', fields.source)
    if (fields.version) form.append('version', fields.version)
    return apiClient.post<DocumentItem>(`/knowledge-bases/${kbId}/documents`, form)
  },
  replaceDocumentFile(documentId: number, file: File, version?: string): Promise<DocumentItem> {
    const form = new FormData()
    form.append('file', file)
    if (version) form.append('version', version)
    return apiClient.put<DocumentItem>(`/documents/${documentId}/file`, form)
  },
  reindexDocument(documentId: number): Promise<DocumentItem> {
    return apiClient.post<DocumentItem>(`/documents/${documentId}/reindex`)
  },
  retryDocument(documentId: number): Promise<DocumentItem> {
    return apiClient.post<DocumentItem>(`/documents/${documentId}/retry`)
  },
  sections(documentId: number, page = 1, pageSize = 100): Promise<PageData<DocumentSection>> {
    return apiClient.get<PageData<DocumentSection>>(`/documents/${documentId}/sections`, {
      query: { page, page_size: pageSize },
    })
  },
  section(documentId: number, sectionId: number): Promise<DocumentSection> {
    return apiClient.get<DocumentSection>(`/documents/${documentId}/sections/${sectionId}`)
  },
  jobs(documentId: number, page = 1, pageSize = 20): Promise<PageData<ProcessingJob>> {
    return apiClient.get<PageData<ProcessingJob>>(`/documents/${documentId}/jobs`, {
      query: { page, page_size: pageSize },
    })
  },
}

export async function downloadDocument(documentId: number, title: string): Promise<void> {
  const headers = new Headers()
  const token = getAccessToken()
  if (token) headers.set('Authorization', `Bearer ${token}`)
  const response = await fetch(`${API_BASE_URL}/documents/${documentId}/file`, {
    headers,
    credentials: 'include',
  })
  if (!response.ok) {
    const payload = await response.json().catch(() => null)
    throw ApiError.fromPayload(payload, response.status)
  }
  const blob = await response.blob()
  const disposition = response.headers.get('Content-Disposition') ?? ''
  const match = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(disposition)
  let filename = title
  if (match?.[1]) {
    try {
      filename = decodeURIComponent(match[1])
    } catch {
      filename = match[1]
    }
  }
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}
