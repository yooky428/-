import type { IconName } from '@/components/ui/icons'
import type { CapabilityKey, RoleCode } from '@/types/auth'

export interface NavItem {
  label: string
  to: string
  icon: IconName
  roles?: RoleCode[]
  capability?: CapabilityKey
}

export interface NavGroup {
  label: string
  items: NavItem[]
}

interface AccessControl {
  hasAnyRole: (...roles: RoleCode[]) => boolean
  can: (capability: CapabilityKey) => boolean
}

export const NAV_GROUPS: NavGroup[] = [
  {
    label: '工作台',
    items: [
      { label: '首页', to: '/home', icon: 'home' },
      { label: '知识问答', to: '/qa', icon: 'chat' },
      { label: '工单中心', to: '/tickets', icon: 'ticket' },
      { label: '问答历史', to: '/history', icon: 'history' },
    ],
  },
  {
    label: '知识运营',
    items: [
      {
        label: '知识库管理',
        to: '/knowledge',
        icon: 'layers',
        roles: ['kb_admin', 'global_admin'],
      },
      {
        label: '知识库回收站',
        to: '/knowledge/recycle',
        icon: 'trash',
        roles: ['kb_admin', 'global_admin'],
      },
      {
        label: '文档管理',
        to: '/docs',
        icon: 'file',
        roles: ['kb_admin', 'global_admin'],
      },
      {
        label: '文档浏览',
        to: '/docs/browse',
        icon: 'book',
        roles: ['agent'],
      },
    ],
  },
  {
    label: '洞察',
    items: [
      {
        label: '反馈洞察',
        to: '/feedback',
        icon: 'inbox',
        roles: ['kb_admin', 'agent', 'global_admin'],
      },
    ],
  },
  {
    label: '系统管理',
    items: [
      {
        label: '账号与角色',
        to: '/accounts',
        icon: 'users',
        capability: 'account_manage',
      },
    ],
  },
]

function canAccess(item: NavItem, auth: AccessControl): boolean {
  if (item.roles && !auth.hasAnyRole(...item.roles)) return false
  if (item.capability && !auth.can(item.capability)) return false
  return true
}

export function filterNavigation(auth: AccessControl): NavGroup[] {
  return NAV_GROUPS.map((group) => ({
    label: group.label,
    items: group.items.filter((item) => canAccess(item, auth)),
  })).filter((group) => group.items.length > 0)
}
