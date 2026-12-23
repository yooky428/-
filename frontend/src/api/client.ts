import { ApiError } from '@/api/errors'
import type { ApiEnvelope } from '@/types/api'

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '/api/v1').replace(/\/$/, '')

let accessToken: string | null = null
let refreshHandler: (() => Promise<boolean>) | null = null

export function setAccessToken(token: string | null): void {
  accessToken = token
}

export function getAccessToken(): string | null {
  return accessToken
}

/**
 * 由 auth store 注册。收到 401 时 client 会单飞刷新一次，成功后重放原请求。
 */
export function setRefreshHandler(handler: (() => Promise<boolean>) | null): void {
  refreshHandler = handler
}

export type QueryValue = string | number | boolean | null | undefined

export interface RequestOptions extends Omit<RequestInit, 'body'> {
  body?: unknown
  query?: Record<string, QueryValue>
  skipAuthRefresh?: boolean
}

function buildUrl(path: string, query?: Record<string, QueryValue>): string {
  const normalizedPath = path.startsWith('/') ? path : `/${path}`
  const url = `${API_BASE_URL}${normalizedPath}`
  if (!query) return url

  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value === undefined || value === null || value === '') continue
    search.set(key, String(value))
  }
  const suffix = search.toString()
  return suffix ? `${url}?${suffix}` : url
}

/** 拼接同源 API 地址，供 <img>、下载链接等不经过 fetch 的场景使用。 */
export function apiUrl(path: string): string {
  return buildUrl(path)
}

function buildRequestId(): string {
  const random =
    typeof crypto !== 'undefined' && 'randomUUID' in crypto
      ? crypto.randomUUID()
      : Math.random().toString(36).slice(2)
  return `web_${random}`
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { body, query, skipAuthRefresh = false, headers: customHeaders, ...init } = options
  const headers = new Headers(customHeaders)
  headers.set('X-Request-ID', buildRequestId())
  headers.set('Accept', 'application/json')

  let requestBody: BodyInit | undefined
  if (body instanceof FormData || body instanceof Blob || typeof body === 'string') {
    requestBody = body
  } else if (body !== undefined) {
    headers.set('Content-Type', 'application/json')
    requestBody = JSON.stringify(body)
  }

  if (accessToken) {
    headers.set('Authorization', `Bearer ${accessToken}`)
  }

  const response = await fetch(buildUrl(path, query), {
    ...init,
    body: requestBody,
    headers,
    credentials: 'include',
  })

  if (response.status === 401 && !skipAuthRefresh && refreshHandler && !path.startsWith('/auth/')) {
    const refreshed = await refreshHandler()
    if (refreshed) {
      return request<T>(path, { ...options, skipAuthRefresh: true })
    }
  }

  const payload = (await response.json().catch(() => null)) as ApiEnvelope<T> | null
  if (!response.ok || !payload || payload.success !== true) {
    throw ApiError.fromPayload(payload, response.status, response.headers.get('X-Request-ID') ?? '')
  }

  return payload.data
}

export const apiClient = {
  get<T>(path: string, options?: Omit<RequestOptions, 'method' | 'body'>): Promise<T> {
    return request<T>(path, { ...options, method: 'GET' })
  },
  post<T>(path: string, body?: unknown, options?: RequestOptions): Promise<T> {
    return request<T>(path, { ...options, method: 'POST', body })
  },
  put<T>(path: string, body?: unknown, options?: RequestOptions): Promise<T> {
    return request<T>(path, { ...options, method: 'PUT', body })
  },
  patch<T>(path: string, body?: unknown, options?: RequestOptions): Promise<T> {
    return request<T>(path, { ...options, method: 'PATCH', body })
  },
  delete<T>(path: string, options?: RequestOptions): Promise<T> {
    return request<T>(path, { ...options, method: 'DELETE' })
  },
}
