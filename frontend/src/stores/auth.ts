import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import { apiClient, isApiError, setAccessToken } from '@/api'
import { registerMockAvatarSource } from '@/app/avatars'
import type {
  Capabilities,
  CapabilityKey,
  KnowledgeBaseAccess,
  LoginPayload,
  LoginResult,
  MeResult,
  ProfileUpdatePayload,
  RoleCode,
  UserBrief,
} from '@/types/auth'
import { EMPTY_CAPABILITIES } from '@/types/auth'

const MOCK_STORAGE_KEY = 'zhihang.mock-auth.v1'
const AUTH_MOCK = import.meta.env.VITE_AUTH_MOCK === 'true'
const RECENT_ACCOUNT_LIMIT = 5
const RECENT_STORAGE_KEY = 'zhihang.recent-accounts.v2'
// 旧版本曾保存明文密码，升级时主动清理。
const LEGACY_RECENT_STORAGE_KEY = 'zhihang.recent-accounts.v1'

export interface RecentAccount {
  key: string
  account: string
  name: string
  rememberToken: string
  lastUsedAt: number
}

function isRecentAccount(value: unknown): value is RecentAccount {
  if (!value || typeof value !== 'object') return false
  const item = value as Partial<RecentAccount>
  return (
    typeof item.key === 'string' &&
    typeof item.account === 'string' &&
    typeof item.name === 'string' &&
    typeof item.rememberToken === 'string' &&
    typeof item.lastUsedAt === 'number'
  )
}

function loadRecentAccounts(): RecentAccount[] {
  if (typeof window === 'undefined') return []
  try {
    window.localStorage.removeItem(LEGACY_RECENT_STORAGE_KEY)
    const raw = window.localStorage.getItem(RECENT_STORAGE_KEY)
    if (!raw) return []
    const parsed: unknown = JSON.parse(raw)
    if (!Array.isArray(parsed)) return []

    const seen = new Set<string>()
    return parsed
      .filter(isRecentAccount)
      .sort((a, b) => b.lastUsedAt - a.lastUsedAt)
      .filter((item) => {
        if (seen.has(item.key)) return false
        seen.add(item.key)
        return true
      })
      .slice(0, RECENT_ACCOUNT_LIMIT)
  } catch {
    return []
  }
}

function saveRecentAccounts(accounts: RecentAccount[]): void {
  if (typeof window === 'undefined') return
  try {
    window.localStorage.setItem(RECENT_STORAGE_KEY, JSON.stringify(accounts))
  } catch {
    // 存储不可用（隐私模式/配额）时仅保留内存状态。
  }
}

function removeRecentAccounts(): void {
  if (typeof window === 'undefined') return
  try {
    window.localStorage.removeItem(RECENT_STORAGE_KEY)
  } catch {
    // 忽略存储异常。
  }
}

function readFileAsDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result))
    reader.onerror = () => reject(new Error('读取图片失败，请重新选择'))
    reader.readAsDataURL(file)
  })
}

const MOCK_USER: UserBrief = {
  id: 1,
  name: '演示管理员',
  email: 'demo@zhihang.local',
  phone: null,
  avatar_key: null,
  status: 'active',
  roles: ['global_admin'],
}

const MOCK_CAPABILITIES: Capabilities = {
  account_manage: true,
  kb_create: true,
  kb_manage_all: true,
  ticket_read_all: true,
  ticket_reply: false,
  ticket_close: false,
  feedback_read_all: true,
  feedback_read_managed_kb: true,
  history_read_all: true,
}

const ROLE_LABELS: Record<RoleCode, string> = {
  user: '普通用户',
  kb_admin: '知识库管理员',
  agent: '客服人员',
  global_admin: '全局管理员',
}

function readMockSession(): boolean {
  try {
    return window.sessionStorage.getItem(MOCK_STORAGE_KEY) === '1'
  } catch {
    return false
  }
}

export const useAuthStore = defineStore('auth', () => {
  const user = ref<UserBrief | null>(null)
  const roles = ref<RoleCode[]>([])
  const capabilities = ref<Capabilities>({ ...EMPTY_CAPABILITIES })
  const knowledgeBases = ref<KnowledgeBaseAccess[]>([])
  const initialized = ref(false)
  // 持久化在 localStorage，刷新或重开浏览器后仍可快速切换；可在登录页一键清空。
  const recentAccounts = ref<RecentAccount[]>(loadRecentAccounts())

  const isAuthenticated = computed(() => user.value !== null)
  const isMock = AUTH_MOCK
  const roleLabel = computed(() => {
    const current = roles.value
    if (current.includes('global_admin')) return ROLE_LABELS.global_admin
    if (current.includes('kb_admin')) return ROLE_LABELS.kb_admin
    if (current.includes('agent')) return ROLE_LABELS.agent
    return ROLE_LABELS.user
  })

  function clear(): void {
    setAccessToken(null)
    user.value = null
    roles.value = []
    capabilities.value = { ...EMPTY_CAPABILITIES }
    knowledgeBases.value = []
  }

  function applyMockSession(): void {
    setAccessToken('mock-access-token')
    user.value = { ...MOCK_USER }
    roles.value = [...MOCK_USER.roles]
    capabilities.value = { ...MOCK_CAPABILITIES }
    knowledgeBases.value = []
    try {
      window.sessionStorage.setItem(MOCK_STORAGE_KEY, '1')
    } catch {
      // 忽略存储异常。
    }
  }

  function syncRecentAccountName(name: string, email: string, phone?: string | null): void {
    const keys = new Set([email.trim().toLowerCase()])
    if (phone) keys.add(phone.trim())
    if (!recentAccounts.value.some((item) => keys.has(item.key) && item.name !== name)) return
    recentAccounts.value = recentAccounts.value.map((item) =>
      keys.has(item.key) ? { ...item, name } : item,
    )
    saveRecentAccounts(recentAccounts.value)
  }

  function applyMe(result: MeResult): void {
    user.value = result.user
    roles.value = result.roles
    capabilities.value = result.capabilities
    knowledgeBases.value = result.knowledge_bases
    syncRecentAccountName(result.user.name, result.user.email, result.user.phone)
  }

  async function loadMe(): Promise<void> {
    applyMe(await apiClient.get<MeResult>('/auth/me'))
  }

  async function updateProfile(payload: ProfileUpdatePayload): Promise<void> {
    if (!user.value) throw new Error('请先登录')
    if (AUTH_MOCK) {
      const current = user.value
      user.value = {
        ...current,
        name: payload.name,
        avatar_key: payload.avatar_key === undefined ? current.avatar_key : payload.avatar_key,
      }
      syncRecentAccountName(payload.name, current.email, current.phone)
      return
    }
    applyMe(await apiClient.patch<MeResult>('/auth/me', payload))
  }

  async function uploadAvatar(file: File): Promise<void> {
    if (!user.value) throw new Error('请先登录')
    if (AUTH_MOCK) {
      // 演示模式没有后端文件服务：把图片放在内存映射中，供预览直接使用。
      const token = `mock-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`
      registerMockAvatarSource(token, await readFileAsDataUrl(file))
      user.value = { ...user.value, avatar_key: `custom:${token}` }
      return
    }
    const form = new FormData()
    form.append('file', file)
    applyMe(await apiClient.post<MeResult>('/auth/me/avatar', form))
  }

  async function changePassword(currentPassword: string, newPassword: string): Promise<void> {
    if (!user.value) throw new Error('请先登录')
    if (AUTH_MOCK) {
      throw new Error('演示模式不支持修改密码')
    }
    await apiClient.post('/auth/change-password', {
      current_password: currentPassword,
      new_password: newPassword,
    })
    removeRecentAccount(user.value.email.trim().toLowerCase())
    if (user.value.phone) removeRecentAccount(user.value.phone)
    clear()
    initialized.value = true
  }

  function removeRecentAccount(key: string): void {
    recentAccounts.value = recentAccounts.value.filter((item) => item.key !== key)
    saveRecentAccounts(recentAccounts.value)
  }

  async function forgetRememberToken(rememberToken: string): Promise<void> {
    if (AUTH_MOCK || !rememberToken) return
    try {
      await apiClient.post(
        '/auth/forget',
        { remember_token: rememberToken },
        {
          skipAuthRefresh: true,
        },
      )
    } catch {
      // 撤销失败不影响本地移除；令牌到期后会自然失效。
    }
  }

  function rememberAccount(account: string, name: string, rememberToken: string): void {
    const trimmed = account.trim()
    if (!name || !trimmed || !rememberToken) return

    const key = trimmed.toLowerCase()
    const previous = recentAccounts.value
    const replaced = previous.find((item) => item.key === key)
    if (replaced && replaced.rememberToken !== rememberToken) {
      void forgetRememberToken(replaced.rememberToken)
    }

    const entry: RecentAccount = {
      key,
      account: trimmed,
      name,
      rememberToken,
      lastUsedAt: Date.now(),
    }
    const next = [entry, ...previous.filter((item) => item.key !== key)]
    const evicted = next.slice(RECENT_ACCOUNT_LIMIT)
    for (const item of evicted) {
      void forgetRememberToken(item.rememberToken)
    }
    recentAccounts.value = next.slice(0, RECENT_ACCOUNT_LIMIT)
    saveRecentAccounts(recentAccounts.value)
  }

  function touchRecentAccount(rememberToken: string, name?: string): void {
    const entry = recentAccounts.value.find((item) => item.rememberToken === rememberToken)
    if (!entry) return
    const updated: RecentAccount = {
      ...entry,
      name: name || entry.name,
      lastUsedAt: Date.now(),
    }
    recentAccounts.value = [
      updated,
      ...recentAccounts.value.filter((item) => item.key !== entry.key),
    ]
    saveRecentAccounts(recentAccounts.value)
  }

  function clearRecentAccounts(): void {
    const tokens = recentAccounts.value.map((item) => item.rememberToken)
    recentAccounts.value = []
    removeRecentAccounts()
    for (const token of tokens) {
      void forgetRememberToken(token)
    }
  }

  async function login(payload: LoginPayload): Promise<void> {
    if (AUTH_MOCK) {
      if (!payload.account.trim() || !payload.password) {
        throw new Error('请输入账号和密码')
      }
      applyMockSession()
      initialized.value = true
      return
    }

    const result = await apiClient.post<LoginResult>('/auth/login', payload, {
      skipAuthRefresh: true,
    })
    setAccessToken(result.access_token)
    try {
      await loadMe()
    } catch (error) {
      clear()
      throw error
    }
    if (result.remember_token) {
      rememberAccount(payload.account, result.user.name, result.remember_token)
    }
    initialized.value = true
  }

  async function switchAccount(payload: {
    rememberToken: string
    captchaId: string
    captchaCode: string
  }): Promise<void> {
    if (AUTH_MOCK) {
      throw new Error('演示模式不支持记住登录')
    }

    try {
      const result = await apiClient.post<LoginResult>(
        '/auth/switch',
        {
          remember_token: payload.rememberToken,
          captcha_id: payload.captchaId,
          captcha_code: payload.captchaCode,
        },
        { skipAuthRefresh: true },
      )
      setAccessToken(result.access_token)
      try {
        await loadMe()
      } catch (error) {
        clear()
        throw error
      }
      if (result.remember_token) {
        const entry = recentAccounts.value.find(
          (item) => item.rememberToken === payload.rememberToken,
        )
        rememberAccount(
          entry?.account ?? result.user.email,
          result.user.name,
          result.remember_token,
        )
      } else {
        touchRecentAccount(payload.rememberToken, result.user.name)
      }
      initialized.value = true
    } catch (error) {
      if (isApiError(error) && error.code === 'REMEMBER_TOKEN_INVALID') {
        const stale = recentAccounts.value.find(
          (item) => item.rememberToken === payload.rememberToken,
        )
        if (stale) removeRecentAccount(stale.key)
      }
      throw error
    }
  }

  async function refresh(): Promise<boolean> {
    if (AUTH_MOCK) {
      if (readMockSession()) {
        applyMockSession()
        return true
      }
      return false
    }

    try {
      const result = await apiClient.post<LoginResult>('/auth/refresh', undefined, {
        skipAuthRefresh: true,
      })
      setAccessToken(result.access_token)
      await loadMe()
      return true
    } catch {
      clear()
      return false
    }
  }

  let bootstrapPromise: Promise<void> | null = null

  async function bootstrap(): Promise<void> {
    if (initialized.value) return
    if (!bootstrapPromise) {
      bootstrapPromise = (async () => {
        if (AUTH_MOCK) {
          if (readMockSession()) applyMockSession()
        } else {
          await refresh()
        }
        initialized.value = true
      })().finally(() => {
        bootstrapPromise = null
      })
    }
    return bootstrapPromise
  }

  async function logout(): Promise<void> {
    if (AUTH_MOCK) {
      try {
        window.sessionStorage.removeItem(MOCK_STORAGE_KEY)
      } catch {
        // 忽略存储异常。
      }
      clear()
      initialized.value = true
      return
    }

    try {
      await apiClient.post('/auth/logout', undefined, { skipAuthRefresh: true })
    } catch {
      // 退出接口失败不阻断本地状态清理。
    } finally {
      clear()
      initialized.value = true
    }
  }

  function hasRole(role: RoleCode): boolean {
    return roles.value.includes(role)
  }

  function hasAnyRole(...required: RoleCode[]): boolean {
    return required.some((role) => roles.value.includes(role))
  }

  function can(capability: CapabilityKey): boolean {
    return capabilities.value[capability] === true
  }

  return {
    user,
    roles,
    capabilities,
    knowledgeBases,
    initialized,
    recentAccounts,
    clearRecentAccounts,
    isAuthenticated,
    isMock,
    roleLabel,
    bootstrap,
    login,
    switchAccount,
    refresh,
    logout,
    loadMe,
    updateProfile,
    uploadAvatar,
    changePassword,
    clear,
    hasRole,
    hasAnyRole,
    can,
  }
})
