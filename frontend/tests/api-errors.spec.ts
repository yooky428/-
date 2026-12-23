import { describe, expect, it } from 'vitest'

import { ApiError, errorMessage, isApiError } from '@/api/errors'

describe('统一错误模型', () => {
  it('从统一失败响应构造 ApiError', () => {
    const error = ApiError.fromPayload(
      {
        success: false,
        code: 'AUTH_INVALID_CREDENTIALS',
        message: '邮箱或密码错误',
        details: [{ field: 'email', reason: 'not found' }],
        request_id: 'req_123',
      },
      401,
    )

    expect(error.status).toBe(401)
    expect(error.code).toBe('AUTH_INVALID_CREDENTIALS')
    expect(error.message).toBe('邮箱或密码错误')
    expect(error.details).toEqual([{ field: 'email', reason: 'not found' }])
    expect(error.requestId).toBe('req_123')
  })

  it('非结构化响应回退到 INTERNAL_ERROR', () => {
    const error = ApiError.fromPayload('<html>502</html>', 502, 'req_456')
    expect(error.code).toBe('INTERNAL_ERROR')
    expect(error.requestId).toBe('req_456')
    expect(error.details).toBeNull()
  })

  it('errorMessage 优先使用 ApiError 文案', () => {
    const error = new ApiError('没有权限', { status: 403, code: 'AUTH_FORBIDDEN' })
    expect(isApiError(error)).toBe(true)
    expect(errorMessage(error)).toBe('没有权限')
    expect(errorMessage(new Error('网络异常'))).toBe('网络异常')
    expect(errorMessage('unknown')).toBe('操作失败，请稍后重试')
  })
})
