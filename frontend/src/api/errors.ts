import type { ErrorDetail } from '@/types/api'

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly details: ErrorDetail[] | null
  readonly requestId: string

  constructor(
    message: string,
    options: {
      status: number
      code: string
      details?: ErrorDetail[] | null
      requestId?: string
    },
  ) {
    super(message)
    this.name = 'ApiError'
    this.status = options.status
    this.code = options.code
    this.details = options.details ?? null
    this.requestId = options.requestId ?? ''
  }

  static fromPayload(payload: unknown, status: number, requestId = ''): ApiError {
    if (payload && typeof payload === 'object') {
      const candidate = payload as {
        code?: unknown
        message?: unknown
        details?: unknown
        request_id?: unknown
      }
      return new ApiError(typeof candidate.message === 'string' ? candidate.message : '请求失败', {
        status,
        code: typeof candidate.code === 'string' ? candidate.code : 'INTERNAL_ERROR',
        details: Array.isArray(candidate.details) ? (candidate.details as ErrorDetail[]) : null,
        requestId: typeof candidate.request_id === 'string' ? candidate.request_id : requestId,
      })
    }

    return new ApiError('请求失败，请稍后重试', {
      status,
      code: 'INTERNAL_ERROR',
      requestId,
    })
  }
}

export function isApiError(error: unknown): error is ApiError {
  return error instanceof ApiError
}

export function errorMessage(error: unknown, fallback = '操作失败，请稍后重试'): string {
  if (isApiError(error)) return error.message
  if (error instanceof Error && error.message) return error.message
  return fallback
}
