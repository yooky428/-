import { apiClient, getAccessToken } from '@/api/client'
import { ApiError } from '@/api/errors'
import type { PageData } from '@/types/api'
import type {
  FeedbackItem,
  FeedbackRating,
  HistoryDetail,
  HistoryItem,
  HomeSummary,
  NotificationItem,
  QaMessage,
  QaOutcome,
  QaThread,
  QaSuggestion,
  Ticket,
  TicketDetail,
  TicketMessage,
  TicketSource,
  TicketStatus,
} from '@/types/workbench'

export interface TicketListQuery {
  page?: number
  page_size?: number
  status?: TicketStatus | ''
  source?: TicketSource | ''
  creator_user_id?: number
  knowledge_base_id?: number
  q?: string
  sort?: 'updated_at_desc' | 'created_at_desc'
}

export interface HistoryListQuery {
  page?: number
  page_size?: number
  q?: string
  created_from?: string
  created_to?: string
  outcome?: QaOutcome | ''
  user_id?: number
  include_hidden?: boolean
}

export const workbenchApi = {
  homeSummary(): Promise<HomeSummary> {
    return apiClient.get<HomeSummary>('/home/summary')
  },

  qaThreads(page = 1, pageSize = 50): Promise<PageData<QaThread>> {
    return apiClient.get<PageData<QaThread>>('/qa/threads', {
      query: { page, page_size: pageSize },
    })
  },
  createThread(title?: string): Promise<QaThread> {
    return apiClient.post<QaThread>('/qa/threads', title ? { title } : {})
  },
  updateThread(threadId: number, payload: { title?: string; pinned?: boolean }): Promise<QaThread> {
    return apiClient.patch<QaThread>(`/qa/threads/${threadId}`, payload)
  },
  deleteThread(threadId: number): Promise<{ deleted: boolean; thread_id: number }> {
    return apiClient.delete(`/qa/threads/${threadId}`)
  },
  threadMessages(threadId: number): Promise<PageData<QaMessage>> {
    return apiClient.get<PageData<QaMessage>>(`/qa/threads/${threadId}/messages`, {
      query: { page_size: 100 },
    })
  },
  suggestions(): Promise<PageData<QaSuggestion>> {
    return apiClient.get<PageData<QaSuggestion>>('/qa/suggestions', {
      query: { page_size: 6 },
    })
  },
  stopRequest(requestId: string): Promise<{ stopping: boolean }> {
    return apiClient.post(`/qa/requests/${requestId}/stop`)
  },
  feedback(runId: number, rating: FeedbackRating, reason = ''): Promise<FeedbackItem> {
    return apiClient.put<FeedbackItem>(`/qa/runs/${runId}/feedback`, { rating, reason })
  },
  deleteFeedback(runId: number): Promise<{ deleted: boolean }> {
    return apiClient.delete(`/qa/runs/${runId}/feedback`)
  },

  tickets(query: TicketListQuery = {}): Promise<PageData<Ticket>> {
    return apiClient.get<PageData<Ticket>>('/tickets', { query: { ...query } })
  },
  createTicket(payload: {
    subject: string
    question: string
    knowledge_base_id?: number | null
    qa_run_id?: number | null
    reason?: string
    scope_text?: string
  }): Promise<TicketDetail> {
    return apiClient.post<TicketDetail>('/tickets', payload)
  },
  ticketDetail(ticketId: number): Promise<TicketDetail> {
    return apiClient.get<TicketDetail>(`/tickets/${ticketId}`)
  },
  ticketMessages(ticketId: number): Promise<PageData<TicketMessage>> {
    return apiClient.get<PageData<TicketMessage>>(`/tickets/${ticketId}/messages`, {
      query: { page_size: 100 },
    })
  },
  replyTicket(ticketId: number, body: string, internal = false): Promise<TicketMessage> {
    return apiClient.post<TicketMessage>(`/tickets/${ticketId}/messages`, { body, internal })
  },
  cancelTicket(ticketId: number): Promise<TicketDetail> {
    return apiClient.post<TicketDetail>(`/tickets/${ticketId}/cancel`)
  },
  closeTicket(ticketId: number): Promise<TicketDetail> {
    return apiClient.post<TicketDetail>(`/tickets/${ticketId}/close`)
  },

  notifications(page = 1, pageSize = 8): Promise<PageData<NotificationItem>> {
    return apiClient.get<PageData<NotificationItem>>('/notifications', {
      query: { page, page_size: pageSize },
    })
  },
  unreadCount(): Promise<{ count: number }> {
    return apiClient.get<{ count: number }>('/notifications/unread-count')
  },
  readNotification(notificationId: number): Promise<NotificationItem> {
    return apiClient.post<NotificationItem>(`/notifications/${notificationId}/read`)
  },
  readAllNotifications(): Promise<{ updated_count: number }> {
    return apiClient.post<{ updated_count: number }>('/notifications/read-all')
  },

  history(query: HistoryListQuery = {}): Promise<PageData<HistoryItem>> {
    return apiClient.get<PageData<HistoryItem>>('/history', { query: { ...query } })
  },
  historyDetail(runId: number): Promise<HistoryDetail> {
    return apiClient.get<HistoryDetail>(`/history/${runId}`)
  },
  deleteHistory(runId: number): Promise<{ deleted: boolean; run_id: number }> {
    return apiClient.delete(`/history/${runId}`)
  },
  clearHistory(): Promise<{ hidden_count: number }> {
    return apiClient.delete('/history')
  },
}

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '/api/v1').replace(/\/$/, '')

export async function downloadHistory(): Promise<void> {
  const headers = new Headers()
  const token = getAccessToken()
  if (token) headers.set('Authorization', `Bearer ${token}`)
  const response = await fetch(`${API_BASE_URL}/history/export`, {
    headers,
    credentials: 'include',
  })
  if (!response.ok) {
    const payload = await response.json().catch(() => null)
    throw ApiError.fromPayload(payload, response.status)
  }
  const blob = await response.blob()
  const disposition = response.headers.get('Content-Disposition') ?? ''
  const match = /filename="?([^";]+)"?/.exec(disposition)
  const filename = match?.[1] || 'zhihang-history.json'
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}
