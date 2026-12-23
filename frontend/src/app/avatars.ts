import { apiUrl } from '@/api'
import type { IconName } from '@/components/ui/icons'
import type { AvatarKey } from '@/types/auth'

export interface AvatarPreset {
  key: AvatarKey
  label: string
  icon: IconName
  gradient: string
}

export const AVATAR_PRESETS: AvatarPreset[] = [
  {
    key: 'spark',
    label: '星火',
    icon: 'spark',
    gradient: 'linear-gradient(135deg, #6366f1, #a855f7)',
  },
  {
    key: 'orbit',
    label: '轨道',
    icon: 'globe',
    gradient: 'linear-gradient(135deg, #2563eb, #06b6d4)',
  },
  {
    key: 'leaf',
    label: '新叶',
    icon: 'leaf',
    gradient: 'linear-gradient(135deg, #10b981, #0f766e)',
  },
  {
    key: 'sun',
    label: '晨光',
    icon: 'sun',
    gradient: 'linear-gradient(135deg, #f59e0b, #f97316)',
  },
  {
    key: 'flame',
    label: '热望',
    icon: 'flame',
    gradient: 'linear-gradient(135deg, #f97316, #ef4444)',
  },
  {
    key: 'wave',
    label: '潮汐',
    icon: 'wave',
    gradient: 'linear-gradient(135deg, #06b6d4, #3b82f6)',
  },
  {
    key: 'moon',
    label: '夜空',
    icon: 'moon',
    gradient: 'linear-gradient(135deg, #475569, #0f172a)',
  },
  {
    key: 'shield',
    label: '守护',
    icon: 'shield',
    gradient: 'linear-gradient(135deg, #0d9488, #0369a1)',
  },
  {
    key: 'star',
    label: '星辰',
    icon: 'star',
    gradient: 'linear-gradient(135deg, #db2777, #9333ea)',
  },
  {
    key: 'book',
    label: '书页',
    icon: 'book',
    gradient: 'linear-gradient(135deg, #d97706, #9a3412)',
  },
  {
    key: 'mountain',
    label: '远山',
    icon: 'mountain',
    gradient: 'linear-gradient(135deg, #65a30d, #166534)',
  },
  {
    key: 'heart',
    label: '心意',
    icon: 'heart',
    gradient: 'linear-gradient(135deg, #ec4899, #be123c)',
  },
]

const AVATAR_PRESET_MAP = new Map(AVATAR_PRESETS.map((preset) => [preset.key, preset]))

const CUSTOM_AVATAR_PREFIX = 'custom:'
const CUSTOM_TOKEN_PATTERN = /^[A-Za-z0-9_-]{20,32}$/
// 演示模式没有后端文件服务，用内存映射让上传后的预览仍然可见。
const mockAvatarSources = new Map<string, string>()

export function getAvatarPreset(key: string | null | undefined): AvatarPreset | null {
  if (!key) return null
  return AVATAR_PRESET_MAP.get(key as AvatarKey) ?? null
}

export function isAvatarKey(value: string | null | undefined): value is AvatarKey {
  return Boolean(value && AVATAR_PRESET_MAP.has(value as AvatarKey))
}

export function getCustomAvatarToken(value: string | null | undefined): string | null {
  if (!value || !value.startsWith(CUSTOM_AVATAR_PREFIX)) return null
  const token = value.slice(CUSTOM_AVATAR_PREFIX.length)
  return CUSTOM_TOKEN_PATTERN.test(token) ? token : null
}

export function isCustomAvatar(value: string | null | undefined): value is `custom:${string}` {
  return getCustomAvatarToken(value) !== null
}

export function getCustomAvatarUrl(value: string | null | undefined): string | null {
  const token = getCustomAvatarToken(value)
  if (!token) return null
  return mockAvatarSources.get(token) ?? apiUrl(`/avatars/${token}`)
}

export function registerMockAvatarSource(token: string, source: string): void {
  mockAvatarSources.set(token, source)
}
