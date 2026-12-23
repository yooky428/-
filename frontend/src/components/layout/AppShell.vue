<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'

import AppHeader from '@/components/layout/AppHeader.vue'
import AppSidebar from '@/components/layout/AppSidebar.vue'

const SIDEBAR_COLLAPSED_KEY = 'zhihang.sidebar.collapsed.v1'

function readCollapsed(): boolean {
  try {
    return window.localStorage.getItem(SIDEBAR_COLLAPSED_KEY) === '1'
  } catch {
    return false
  }
}

const route = useRoute()
const sidebarOpen = ref(false)
const sidebarCollapsed = ref(readCollapsed())
const title = computed(() => (typeof route.meta.title === 'string' ? route.meta.title : '工作台'))
const subtitle = computed(() =>
  typeof route.meta.subtitle === 'string' ? route.meta.subtitle : '',
)

function toggleSidebarCollapse(): void {
  sidebarCollapsed.value = !sidebarCollapsed.value
  try {
    window.localStorage.setItem(SIDEBAR_COLLAPSED_KEY, sidebarCollapsed.value ? '1' : '0')
  } catch {
    // 隐私模式下忽略持久化失败。
  }
}
</script>

<template>
  <div class="app-shell">
    <AppSidebar
      :open="sidebarOpen"
      :collapsed="sidebarCollapsed"
      @close="sidebarOpen = false"
      @toggle-collapse="toggleSidebarCollapse"
    />
    <div class="app-main">
      <AppHeader :title="title" :subtitle="subtitle" @toggle-menu="sidebarOpen = !sidebarOpen" />
      <main class="workspace-content">
        <RouterView />
      </main>
    </div>
    <div v-if="sidebarOpen" class="sidebar-overlay" @click="sidebarOpen = false" />
  </div>
</template>
