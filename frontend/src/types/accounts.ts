import type { AccountStatus, AvatarValue, RoleCode } from '@/types/auth'

export interface KnowledgeBaseMembership {
  knowledge_base_id: number
  knowledge_base_name: string
  is_admin: boolean
  joined_at: string
}

export interface AccountItem {
  id: number
  name: string
  email: string
  phone: string | null
  avatar_key: AvatarValue | null
  status: AccountStatus
  roles: RoleCode[]
  knowledge_base_count: number
  admin_knowledge_base_count: number
  disabled_at: string | null
  disabled_by_user_id: number | null
  is_self: boolean
  created_at: string
  updated_at: string
}

export interface AccountDetail extends AccountItem {
  knowledge_base_memberships: KnowledgeBaseMembership[]
}

export interface AccountListQuery {
  page?: number
  page_size?: number
  q?: string
  role_code?: RoleCode | ''
  status?: AccountStatus | ''
}

export const ROLE_LABELS: Record<RoleCode, string> = {
  user: '普通用户',
  kb_admin: '知识库管理员',
  agent: '客服人员',
  global_admin: '全局管理员',
}

export const ROLE_ORDER: RoleCode[] = ['global_admin', 'kb_admin', 'agent', 'user']
