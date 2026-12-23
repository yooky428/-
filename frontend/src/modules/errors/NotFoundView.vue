<script setup lang="ts">
import AppIcon from '@/components/ui/AppIcon.vue'
</script>

<template>
  <section class="error-page">
    <div class="error-card">
      <span class="placeholder-icon"><AppIcon name="search" :size="26" /></span>
      <p class="eyebrow">404 · Not found</p>
      <h1>页面不存在</h1>
      <p>链接可能已失效，或你没有查看该资源的权限。</p>
      <RouterLink to="/home" class="btn btn-primary btn-md">
        <AppIcon name="arrowLeft" :size="16" />
        返回工作台
      </RouterLink>
    </div>
  </section>
</template>
