import type { CapabilityKey, RoleCode } from '@/types/auth'

export {}

declare module 'vue-router' {
  interface RouteMeta {
    title?: string
    subtitle?: string
    /** 无需登录即可访问 */
    public?: boolean
    requiresAuth?: boolean
    roles?: RoleCode[]
    capability?: CapabilityKey
  }
}
