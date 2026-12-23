import { getAccessToken } from '@/api/client'
import { ApiError } from '@/api/errors'

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '/api/v1').replace(/\/$/, '')

export interface SseEvent<T = unknown> {
  event: string
  data: T
  id?: string
}

export interface StreamSseOptions {
  method?: 'GET' | 'POST'
  body?: unknown
  signal?: AbortSignal
  headers?: HeadersInit
  onEvent: (event: SseEvent) => void
}

function parseData(raw: string): unknown {
  if (!raw) return ''
  try {
    return JSON.parse(raw)
  } catch {
    return raw
  }
}

function parseBlock(block: string): SseEvent | null {
  let event = 'message'
  let id: string | undefined
  const dataLines: string[] = []

  for (const line of block.split('\n')) {
    if (!line || line.startsWith(':')) continue
    const colon = line.indexOf(':')
    const field = colon === -1 ? line : line.slice(0, colon)
    const value = colon === -1 ? '' : line.slice(colon + 1).replace(/^ /, '')

    if (field === 'event') event = value
    else if (field === 'data') dataLines.push(value)
    else if (field === 'id') id = value
  }

  if (dataLines.length === 0) return null
  return { event, data: parseData(dataLines.join('\n')), ...(id ? { id } : {}) }
}

/**
 * 基于 fetch 的 SSE 客户端。问答为 POST + 单向下行，不使用 EventSource。
 */
export async function streamSse(path: string, options: StreamSseOptions): Promise<void> {
  const { method = 'POST', body, signal, headers: customHeaders, onEvent } = options
  const headers = new Headers(customHeaders)
  headers.set('Accept', 'text/event-stream')
  headers.set('X-Request-ID', `web_${crypto.randomUUID()}`)

  const token = getAccessToken()
  if (token) headers.set('Authorization', `Bearer ${token}`)

  let requestBody: BodyInit | undefined
  if (body !== undefined) {
    headers.set('Content-Type', 'application/json')
    requestBody = JSON.stringify(body)
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    method,
    headers,
    body: requestBody,
    signal,
    credentials: 'include',
  })

  if (!response.ok) {
    const payload = await response.json().catch(() => null)
    throw ApiError.fromPayload(payload, response.status, response.headers.get('X-Request-ID') ?? '')
  }

  if (!response.body) {
    throw new ApiError('服务端未返回流式响应', {
      status: response.status,
      code: 'INTERNAL_ERROR',
    })
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) break

      buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n')
      let boundary = buffer.indexOf('\n\n')
      while (boundary !== -1) {
        const block = buffer.slice(0, boundary)
        buffer = buffer.slice(boundary + 2)
        const event = parseBlock(block)
        if (event) onEvent(event)
        boundary = buffer.indexOf('\n\n')
      }
    }

    const tail = parseBlock(buffer.trim())
    if (tail) onEvent(tail)
  } finally {
    reader.releaseLock()
  }
}
