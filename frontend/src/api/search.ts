import { apiClient } from '@/api/client'
import type { PageData } from '@/types/api'

export interface SearchResultItem {
  document_id: number
  document_title: string
  knowledge_base_id: number
  knowledge_base_name: string
  section_id: number | null
  section_title: string
  page: number | null
  snippet: string
  owner: { id: number; name: string }
  updated_at: string
}

export const searchApi = {
  documents(
    q: string,
    page = 1,
    pageSize = 8,
    knowledgeBaseIds?: number[],
  ): Promise<PageData<SearchResultItem>> {
    return apiClient.get<PageData<SearchResultItem>>('/search/documents', {
      query: {
        q,
        page,
        page_size: pageSize,
        knowledge_base_ids: knowledgeBaseIds?.length ? knowledgeBaseIds.join(',') : undefined,
      },
    })
  },
}
