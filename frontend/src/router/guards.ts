import type { Router } from 'vue-router'

import { useAuthStore } from '@/stores/auth'

export function installGuards(router: Router): void {
  router.beforeEach(async (to) => {
    const auth = useAuthStore()
    await auth.bootstrap()

    const requiresAuth = to.meta.requiresAuth ?? !to.meta.public
    if (requiresAuth && !auth.isAuthenticated) {
      return {
        name: 'login',
        query: { redirect: to.fullPath },
      }
    }

    if (to.name === 'login' && auth.isAuthenticated) {
      const redirect = to.query.redirect
      return typeof redirect === 'string' && redirect.startsWith('/') && !redirect.startsWith('//')
        ? redirect
        : '/home'
    }

    if (to.meta.roles && !auth.hasAnyRole(...to.meta.roles)) {
      return { name: 'forbidden' }
    }

    if (to.meta.capability && !auth.can(to.meta.capability)) {
      return { name: 'forbidden' }
    }

    return true
  })

  router.afterEach((to) => {
    document.title = to.meta.title ? `${to.meta.title} · 知航` : '知航 · 企业知识库工单助手'
  })
}
