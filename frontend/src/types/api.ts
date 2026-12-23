export interface ErrorDetail {
  field: string
  reason: string
}

export interface ApiSuccess<T> {
  success: true
  code: string
  message: string
  data: T
  request_id: string
}

export interface ApiFailure {
  success: false
  code: string
  message: string
  details: ErrorDetail[] | null
  request_id: string
}

export type ApiEnvelope<T> = ApiSuccess<T> | ApiFailure

export interface PageData<T> {
  items: T[]
  page: number
  page_size: number
  total: number
  total_pages: number
  has_next: boolean
}

export interface PageQuery {
  page?: number
  page_size?: number
}
