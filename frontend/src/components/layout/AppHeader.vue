<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { workbenchApi } from '@/api/workbench'
import AppIcon from '@/components/ui/AppIcon.vue'
import GlobalSearchDialog from '@/components/layout/GlobalSearchDialog.vue'
import UserAvatar from '@/components/ui/UserAvatar.vue'
import { useAuthStore } from '@/stores/auth'
import { useThemeStore } from '@/stores/theme'
import { useToastStore } from '@/stores/toasts'
import type { NotificationItem, TicketStatus } from '@/types/workbench'

defineProps<{ title: string; subtitle?: string }>()
const emit = defineEmits<{ 'toggle-menu': [] }>()

const auth = useAuthStore()
const theme = useThemeStore()
const toasts = useToastStore()
const router = useRouter()
const menuOpen = ref(false)
const notificationsOpen = ref(false)
const searchOpen = ref(false)
const notifications = ref<NotificationItem[]>([])
const notificationsLoading = ref(false)
const unreadCount = ref(0)
let pollTimer: number | null = null

const themeIcon = computed(() => (theme.effectiveTheme === 'dark' ? 'sun' : 'moon'))
const unreadLabel = computed(() => (unreadCount.value > 99 ? '99+' : String(unreadCount.value)))
const TICKET_STATUS_LABELS: Record<TicketStatus, string> = {
  pending: '待处理',
  replied: '已回复',
  closed: '已关闭',
  cancelled: '已取消',
}

function ticketStatusLabel(status: TicketStatus): string {
  return TICKET_STATUS_LABELS[status]
}

function toggleTheme(): void {
  theme.setTheme(theme.effectiveTheme === 'dark' ? 'light' : 'dark')
}

function openSearch(): void {
  searchOpen.value = true
}

function onGlobalKeydown(event: KeyboardEvent): void {
  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
    event.preventDefault()
    searchOpen.value = true
  }
}

function formatTime(value: string): string {
  const date = new Date(/[zZ]$|[+-]\d\d:\d\d$/.test(value) ? value : `${value}Z`)
  const diff = Date.now() - date.getTime()
  if (diff < 60_000) return '刚刚'
  if (diff < 3_600_000) return `${Math.floor(diff / 60_000)} 分钟前`
  if (diff < 86_400_000) return `${Math.floor(diff / 3_600_000)} 小时前`
  return new Intl.DateTimeFormat('zh-CN', { month: '2-digit', day: '2-digit' }).format(date)
}

async function loadUnreadCount(): Promise<void> {
  if (!auth.isAuthenticated) return
  try {
    const data = await workbenchApi.unreadCount()
    unreadCount.value = data.count
  } catch {
    // 通知轮询失败不打扰用户。
  }
}

async function loadNotifications(): Promise<void> {
  notificationsLoading.value = true
  try {
    const data = await workbenchApi.notifications(1, 10)
    notifications.value = data.items
    unreadCount.value = data.items.filter((item) => !item.read_at).length
    await loadUnreadCount()
  } catch {
    // 顶部入口保持安静失败。
  } finally {
    notificationsLoading.value = false
  }
}

function toggleUserMenu(): void {
  menuOpen.value = !menuOpen.value
  notificationsOpen.value = false
}

function toggleNotifications(): void {
  menuOpen.value = false
  notificationsOpen.value = !notificationsOpen.value
  if (notificationsOpen.value) void loadNotifications()
}

function closeNotifications(): void {
  notificationsOpen.value = false
}

async function openNotification(item: NotificationItem): Promise<void> {
  if (!item.read_at) {
    try {
      const updated = await workbenchApi.readNotification(item.id)
      const index = notifications.value.findIndex((entry) => entry.id === item.id)
      if (index >= 0) notifications.value[index] = updated
      unreadCount.value = Math.max(0, unreadCount.value - 1)
    } catch {
      // 即使标记失败也允许跳转。
    }
  }
  notificationsOpen.value = false
  if (item.ticket_id) {
    await router.push({ path: '/tickets', query: { ticket: String(item.ticket_id) } })
  }
}

async function markAllRead(): Promise<void> {
  if (!unreadCount.value) return
  try {
    const result = await workbenchApi.readAllNotifications()
    const now = new Date().toISOString()
    notifications.value = notifications.value.map((item) => ({
      ...item,
      read_at: item.read_at ?? now,
    }))
    unreadCount.value = 0
    toasts.success(`已读 ${result.updated_count} 条通知`)
  } catch {
    toasts.error('标记已读失败，请稍后重试')
  }
}

async function logout(): Promise<void> {
  menuOpen.value = false
  notificationsOpen.value = false
  await auth.logout()
  await router.push('/login')
}

onMounted(() => {
  window.addEventListener('keydown', onGlobalKeydown)
  void loadUnreadCount()
  pollTimer = window.setInterval(() => {
    if (document.visibilityState === 'visible') void loadUnreadCount()
  }, 45_000)
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onGlobalKeydown)
  if (pollTimer !== null) window.clearInterval(pollTimer)
})
</script>

<template>
  <header class="topbar">
    <div class="topbar-main">
      <button
        type="button"
        class="icon-btn only-mobile"
        aria-label="打开导航"
        @click="emit('toggle-menu')"
      >
        <AppIcon name="menu" :size="20" />
      </button>
      <div class="topbar-title">
        <p class="eyebrow">知航 · 内部工作台</p>
        <h1>{{ title }}</h1>
        <p v-if="subtitle" class="topbar-subtitle">{{ subtitle }}</p>
      </div>
    </div>

    <div class="topbar-actions">
      <button type="button" class="topbar-search" @click="openSearch">
        <AppIcon name="search" :size="15" />
        <span>搜索问题或文档</span>
        <kbd>Ctrl K</kbd>
      </button>

      <button type="button" class="icon-btn" aria-label="切换主题" @click="toggleTheme">
        <AppIcon :name="themeIcon" :size="18" />
      </button>

      <button
        type="button"
        :class="['icon-btn', { 'has-dot': unreadCount > 0 }]"
        :aria-label="unreadCount ? `通知，${unreadCount} 条未读` : '通知'"
        :aria-expanded="notificationsOpen"
        @click="toggleNotifications"
      >
        <AppIcon name="bell" :size="18" />
        <span v-if="unreadCount > 0" class="notification-count">{{ unreadLabel }}</span>
      </button>

      <button type="button" class="user-chip" @click="toggleUserMenu">
        <UserAvatar :name="auth.user?.name ?? '知'" :avatar-key="auth.user?.avatar_key" size="sm" />
        <span class="user-chip-main">
          <strong>{{ auth.user?.name }}</strong>
          <span>{{ auth.roleLabel }}</span>
        </span>
        <AppIcon name="chevronRight" :size="14" class="user-chip-caret" />
      </button>
    </div>

    <div v-if="menuOpen" class="menu-backdrop" @click="menuOpen = false" />
    <div v-if="menuOpen" class="user-dropdown">
      <div class="dropdown-user">
        <UserAvatar :name="auth.user?.name ?? '知'" :avatar-key="auth.user?.avatar_key" size="md" />
        <div>
          <strong>{{ auth.user?.name }}</strong>
          <span>{{ auth.user?.email }}</span>
        </div>
      </div>
      <div class="dropdown-role">
        <span>当前角色</span>
        <strong>{{ auth.roleLabel }}</strong>
      </div>
      <RouterLink to="/settings" class="dropdown-item" @click="menuOpen = false">
        <AppIcon name="settings" :size="16" />
        个性化设置
      </RouterLink>
      <button type="button" class="dropdown-item danger-text" @click="logout">
        <AppIcon name="logout" :size="16" />
        退出登录
      </button>
    </div>

    <div v-if="notificationsOpen" class="menu-backdrop" @click="closeNotifications" />
    <div v-if="notificationsOpen" class="notification-panel">
      <header class="notification-head">
        <div>
          <p class="eyebrow">Inbox</p>
          <h3>通知中心</h3>
        </div>
        <span v-if="unreadCount" class="badge badge-danger">{{ unreadCount }} 条未读</span>
      </header>
      <div v-if="notificationsLoading && !notifications.length" class="notification-empty">
        <span class="spinner" />
        正在加载通知…
      </div>
      <div v-else-if="!notifications.length" class="notification-empty">
        <AppIcon name="bell" :size="20" />
        <strong>暂时没有通知</strong>
        <span>工单有新回复或状态变化时会在这里提醒。</span>
      </div>
      <div v-else class="notification-list">
        <button
          v-for="item in notifications"
          :key="item.id"
          type="button"
          :class="['notification-item', { unread: !item.read_at }]"
          @click="openNotification(item)"
        >
          <span class="notification-dot" :class="{ active: !item.read_at }" />
          <span class="notification-main">
            <span class="notification-title">
              <strong>{{ item.event_label }}</strong>
              <span
                v-if="item.ticket_status"
                :class="['status-pill', `status-${item.ticket_status}`]"
              >
                {{ ticketStatusLabel(item.ticket_status) }}
              </span>
            </span>
            <span class="notification-subject">
              {{ item.ticket_id ? `#${item.ticket_id} ` : '' }}{{ item.ticket_subject }}
            </span>
            <span class="notification-time">{{ formatTime(item.created_at) }}</span>
          </span>
          <AppIcon name="chevronRight" :size="14" />
        </button>
      </div>
      <footer class="notification-foot">
        <button type="button" class="text-btn" :disabled="!unreadCount" @click="markAllRead">
          <AppIcon name="check" :size="14" />
          全部标为已读
        </button>
        <button type="button" class="text-btn" @click="loadNotifications">
          <AppIcon name="refresh" :size="14" />
          刷新
        </button>
      </footer>
    </div>
    <GlobalSearchDialog :open="searchOpen" @close="searchOpen = false" />
  </header>
</template>
