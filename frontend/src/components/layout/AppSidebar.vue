<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { filterNavigation } from '@/app/navigation'
import AppIcon from '@/components/ui/AppIcon.vue'
import UserAvatar from '@/components/ui/UserAvatar.vue'
import { useAuthStore } from '@/stores/auth'

const props = defineProps<{ open: boolean; collapsed: boolean }>()
const emit = defineEmits<{ close: []; 'toggle-collapse': [] }>()

const GROUP_STORAGE_KEY = 'zhihang.sidebar.groups.v1'

function readCollapsedGroups(): string[] {
  try {
    const parsed: unknown = JSON.parse(window.localStorage.getItem(GROUP_STORAGE_KEY) ?? '[]')
    return Array.isArray(parsed)
      ? parsed.filter((item): item is string => typeof item === 'string')
      : []
  } catch {
    return []
  }
}

function persistCollapsedGroups(labels: string[]): void {
  try {
    window.localStorage.setItem(GROUP_STORAGE_KEY, JSON.stringify(labels))
  } catch {
    // 隐私模式下忽略持久化失败。
  }
}

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()

const groups = computed(() => filterNavigation(auth))
const collapsedGroups = ref<string[]>(readCollapsedGroups())
const scopeLabel = computed(() => {
  if (auth.can('kb_manage_all')) return '全部知识库'
  if (auth.knowledgeBases.length > 0) return `${auth.knowledgeBases.length} 个知识库`
  return '按成员授权'
})

function isGroupOpen(label: string): boolean {
  // 图标折叠态不展示分组标题，直接展开全部图标。
  return props.collapsed || !collapsedGroups.value.includes(label)
}

function toggleGroup(label: string): void {
  const next = collapsedGroups.value.includes(label)
    ? collapsedGroups.value.filter((item) => item !== label)
    : [...collapsedGroups.value, label]
  collapsedGroups.value = next
  persistCollapsedGroups(next)
}

// 直接访问或跳转到被折叠分组中的页面时，自动展开对应分组。
watch(
  () => route.path,
  () => {
    const activeGroup = groups.value.find((group) =>
      group.items.some((item) => item.to === route.path),
    )
    if (activeGroup && collapsedGroups.value.includes(activeGroup.label)) {
      const next = collapsedGroups.value.filter((label) => label !== activeGroup.label)
      collapsedGroups.value = next
      persistCollapsedGroups(next)
    }
  },
  { immediate: true },
)

async function logout(): Promise<void> {
  emit('close')
  await auth.logout()
  await router.push('/login')
}
</script>

<template>
  <aside :class="['sidebar', { open, collapsed }]">
    <div class="sidebar-head">
      <RouterLink to="/home" class="brand" title="知航 · 企业知识工单助手" @click="emit('close')">
        <span class="brand-mark">
          <AppIcon name="spark" :size="18" />
        </span>
        <span class="brand-text">
          <strong>知航</strong>
          <span>企业知识工单助手</span>
        </span>
      </RouterLink>
      <button
        type="button"
        class="icon-btn only-mobile"
        aria-label="关闭导航"
        @click="emit('close')"
      >
        <AppIcon name="close" :size="18" />
      </button>
      <button
        type="button"
        class="icon-btn only-desktop collapse-toggle"
        :aria-label="collapsed ? '展开导航' : '折叠导航'"
        :title="collapsed ? '展开导航' : '折叠导航'"
        :aria-expanded="!collapsed"
        @click="emit('toggle-collapse')"
      >
        <AppIcon :name="collapsed ? 'chevronsRight' : 'chevronsLeft'" :size="17" />
      </button>
    </div>

    <div class="workspace-card" title="内部支持空间">
      <span class="workspace-icon">
        <AppIcon name="shield" :size="16" />
      </span>
      <div>
        <strong>内部支持空间</strong>
        <span>{{ scopeLabel }} · {{ auth.roleLabel }}</span>
      </div>
    </div>

    <nav class="nav" aria-label="主导航">
      <div v-for="(group, index) in groups" :key="group.label" class="nav-group">
        <button
          type="button"
          class="nav-label nav-group-toggle"
          :aria-expanded="isGroupOpen(group.label)"
          :aria-controls="`nav-group-${index}`"
          @click="toggleGroup(group.label)"
        >
          <span>{{ group.label }}</span>
          <AppIcon name="chevronRight" :size="14" class="nav-group-chevron" />
        </button>
        <div v-show="isGroupOpen(group.label)" :id="`nav-group-${index}`" class="nav-group-items">
          <RouterLink
            v-for="item in group.items"
            :key="item.to"
            :to="item.to"
            :title="item.label"
            :class="['nav-item', { active: route.path === item.to }]"
            @click="emit('close')"
          >
            <span class="nav-icon"><AppIcon :name="item.icon" :size="17" /></span>
            <span class="nav-text">{{ item.label }}</span>
          </RouterLink>
        </div>
      </div>
    </nav>

    <div class="sidebar-foot">
      <RouterLink to="/settings" class="side-user" title="个性化设置" @click="emit('close')">
        <UserAvatar :name="auth.user?.name ?? '知'" :avatar-key="auth.user?.avatar_key" size="md" />
        <span class="side-user-main">
          <strong>{{ auth.user?.name ?? '未登录' }}</strong>
          <span>{{ auth.roleLabel }}</span>
        </span>
        <AppIcon name="settings" :size="15" />
      </RouterLink>
      <button type="button" class="side-action" title="退出登录" @click="logout">
        <AppIcon name="logout" :size="15" />
        <span class="side-action-text">退出登录</span>
      </button>
    </div>
  </aside>
</template>
