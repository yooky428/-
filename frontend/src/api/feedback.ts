import { apiClient } from '@/api/client'
import type { PageData } from '@/types/api'
import type {
  FeedbackDetail,
  FeedbackListItem,
  FeedbackListQuery,
  FeedbackStats,
  FeedbackStatsQuery,
} from '@/types/feedback'

export const feedbackApi = {
  feedbacks(query: FeedbackListQuery = {}): Promise<PageData<FeedbackListItem>> {
    return apiClient.get<PageData<FeedbackListItem>>('/feedback', { query: { ...query } })
  },
  feedback(feedbackId: number): Promise<FeedbackDetail> {
    return apiClient.get<FeedbackDetail>(`/feedback/${feedbackId}`)
  },
  stats(query: FeedbackStatsQuery = {}): Promise<FeedbackStats> {
    return apiClient.get<FeedbackStats>('/feedback/stats', { query: { ...query } })
  },
}
