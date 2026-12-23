import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'

import AppShell from '@/components/layout/AppShell.vue'

const routes: RouteRecordRaw[] = [
  {
    path: '/login',
    name: 'login',
    component: () => import('@/modules/auth/LoginView.vue'),
    meta: { title: '登录', public: true },
  },
  {
    path: '/',
    component: AppShell,
    meta: { requiresAuth: true },
    children: [
      { path: '', redirect: '/home' },
      {
        path: 'home',
        name: 'home',
        component: () => import('@/modules/home/HomeView.vue'),
        meta: { title: '工作台', subtitle: '今天的待办、最近问答和知识库状态，一屏掌握' },
      },
      {
        path: 'qa',
        name: 'qa',
        component: () => import('@/modules/qa/QaView.vue'),
        meta: { title: '知识问答', subtitle: '基于可访问知识库检索，并给出可追溯的引用' },
      },
      {
        path: 'tickets',
        name: 'tickets',
        component: () => import('@/modules/tickets/TicketsView.vue'),
        meta: { title: '工单中心', subtitle: '查看、回复并关闭由 AI 或用户发起的工单' },
      },
      {
        path: 'history',
        name: 'history',
        component: () => import('@/modules/history/HistoryView.vue'),
        meta: { title: '问答历史', subtitle: '按时间和问题内容回看问答记录与引用快照' },
      },
      {
        path: 'knowledge',
        name: 'knowledge',
        component: () => import('@/modules/knowledge/KnowledgeView.vue'),
        meta: {
          title: '知识库管理',
          subtitle: '知识库是权限的最小单位，成员关系决定检索范围',
          roles: ['kb_admin', 'global_admin'],
        },
      },
      {
        path: 'knowledge/recycle',
        name: 'knowledge-recycle',
        component: () => import('@/modules/knowledge/RecycleView.vue'),
        meta: {
          title: '知识库回收站',
          subtitle: '已删除知识库保留 30 天，可恢复或等待自动清理',
          roles: ['kb_admin', 'global_admin'],
        },
      },
      {
        path: 'docs',
        name: 'documents',
        component: () => import('@/modules/documents/DocumentsView.vue'),
        meta: {
          title: '文档管理',
          subtitle: '上传、解析、索引；文档更新后历史引用保留快照',
          roles: ['kb_admin', 'global_admin'],
        },
      },
      {
        path: 'docs/browse',
        name: 'documents-browse',
        component: () => import('@/modules/documents/DocsBrowseView.vue'),
        meta: {
          title: '文档浏览',
          subtitle: '只读查看你有权访问的文档与章节',
          roles: ['agent'],
        },
      },
      {
        path: 'feedback',
        name: 'feedback',
        component: () => import('@/modules/feedback/FeedbackView.vue'),
        meta: {
          title: '反馈洞察',
          subtitle: '用户反馈是发现知识缺口的起点',
          roles: ['kb_admin', 'agent', 'global_admin'],
        },
      },
      {
        path: 'accounts',
        name: 'accounts',
        component: () => import('@/modules/accounts/AccountsView.vue'),
        meta: {
          title: '账号与角色',
          subtitle: '创建账号、分配全局角色；知识库成员在知识库页维护',
          capability: 'account_manage',
        },
      },
      {
        path: 'settings',
        name: 'settings',
        component: () => import('@/modules/settings/SettingsView.vue'),
        meta: { title: '个性化设置', subtitle: '外观、交互与默认页面偏好' },
      },
    ],
  },
  {
    path: '/forbidden',
    name: 'forbidden',
    component: () => import('@/modules/errors/ForbiddenView.vue'),
    meta: { title: '无访问权限', requiresAuth: true },
  },
  {
    path: '/:pathMatch(.*)*',
    name: 'not-found',
    component: () => import('@/modules/errors/NotFoundView.vue'),
    meta: { title: '页面不存在', public: true },
  },
]

export const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes,
  scrollBehavior() {
    return { top: 0 }
  },
})

export default router
