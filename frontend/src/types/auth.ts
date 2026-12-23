export type RoleCode = 'user' | 'kb_admin' | 'agent' | 'global_admin'

export type AccountStatus = 'active' | 'disabled'

export type AvatarKey =
  | 'spark'
  | 'orbit'
  | 'leaf'
  | 'sun'
  | 'flame'
  | 'wave'
  | 'moon'
  | 'shield'
  | 'star'
  | 'book'
  | 'mountain'
  | 'heart'

/** 自定义头像由服务端以 `custom:<不可猜测令牌>` 表示；预设头像见 AvatarKey。 */
export type AvatarValue = AvatarKey | `custom:${string}`

export interface UserBrief {
  id: number
  name: string
  email: string
  phone: string | null
  avatar_key: AvatarValue | null
  status: AccountStatus
  roles: RoleCode[]
}

export interface ProfileUpdatePayload {
  name: string
  /** 省略表示保持当前头像不变；传 null 表示恢复姓名首字。 */
  avatar_key?: AvatarKey | null
}

export interface CaptchaResult {
  captcha_id: string
  image: string
  expires_in: number
}

export interface LoginPayload {
  account: string
  password: string
  captcha_id: string
  captcha_code: string
}

export interface KnowledgeBaseAccess {
  id: number
  name: string
  is_admin: boolean
  can_manage: boolean
}

export interface Capabilities {
  account_manage: boolean
  kb_create: boolean
  kb_manage_all: boolean
  ticket_read_all: boolean
  ticket_reply: boolean
  ticket_close: boolean
  feedback_read_all: boolean
  feedback_read_managed_kb: boolean
  history_read_all: boolean
}

export type CapabilityKey = keyof Capabilities

export interface LoginResult {
  access_token: string
  token_type: 'Bearer'
  expires_in: number
  user: UserBrief
  /** 仅密码登录返回；用于服务端记住登录与账号快速切换。 */
  remember_token?: string
  remember_expires_in?: number
}

export interface MeResult {
  user: UserBrief
  roles: RoleCode[]
  capabilities: Capabilities
  knowledge_bases: KnowledgeBaseAccess[]
}

export const EMPTY_CAPABILITIES: Capabilities = {
  account_manage: false,
  kb_create: false,
  kb_manage_all: false,
  ticket_read_all: false,
  ticket_reply: false,
  ticket_close: false,
  feedback_read_all: false,
  feedback_read_managed_kb: false,
  history_read_all: false,
}
