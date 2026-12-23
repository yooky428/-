import { describe, expect, it } from 'vitest'

import { filterNavigation } from '@/app/navigation'
import type { CapabilityKey, RoleCode } from '@/types/auth'

function createAccess(roles: RoleCode[], capabilities: CapabilityKey[] = []) {
  return {
    hasAnyRole: (...expected: RoleCode[]) => expected.some((role) => roles.includes(role)),
    can: (capability: CapabilityKey) => capabilities.includes(capability),
  }
}

function visiblePaths(roles: RoleCode[], capabilities: CapabilityKey[] = []): string[] {
  return filterNavigation(createAccess(roles, capabilities)).flatMap((group) =>
    group.items.map((item) => item.to),
  )
}

describe('能力驱动的导航过滤', () => {
  it('普通用户只看到工作台', () => {
    const groups = filterNavigation(createAccess(['user']))
    expect(groups.map((group) => group.label)).toEqual(['工作台'])
    expect(groups[0]?.items.map((item) => item.to)).toEqual([
      '/home',
      '/qa',
      '/tickets',
      '/history',
    ])
  })

  it('客服可见文档浏览与反馈洞察，但看不到知识库管理', () => {
    const paths = visiblePaths(['agent'])
    expect(paths).toContain('/docs/browse')
    expect(paths).toContain('/feedback')
    expect(paths).not.toContain('/knowledge')
    expect(paths).not.toContain('/accounts')
  })

  it('知识库管理员可见管理入口但不含客服专属文档浏览', () => {
    const paths = visiblePaths(['kb_admin'])
    expect(paths).toContain('/knowledge')
    expect(paths).toContain('/docs')
    expect(paths).toContain('/feedback')
    expect(paths).not.toContain('/docs/browse')
  })

  it('全局管理员需具备 account_manage 能力才显示账号管理', () => {
    expect(visiblePaths(['global_admin'])).not.toContain('/accounts')
    expect(visiblePaths(['global_admin'], ['account_manage'])).toContain('/accounts')
  })

  it('无可见项的分组会被移除', () => {
    const groups = filterNavigation(createAccess(['user']))
    expect(groups.every((group) => group.items.length > 0)).toBe(true)
  })
})
