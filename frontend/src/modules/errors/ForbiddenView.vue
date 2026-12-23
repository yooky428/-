<script setup lang="ts">
import AppIcon from '@/components/ui/AppIcon.vue'
</script>

<template>
  <section class="error-page">
    <div class="error-card">
      <span class="placeholder-icon"><AppIcon name="shield" :size="26" /></span>
      <p class="eyebrow">403 · Forbidden</p>
      <h1>没有访问权限</h1>
      <p>
        当前账号的角色或知识库成员关系不允许访问该页面。前端隐藏只用于体验优化，服务端仍会校验。
      </p>
      <RouterLink to="/home" class="btn btn-primary btn-md">
        <AppIcon name="arrowLeft" :size="16" />
        返回工作台
      </RouterLink>
    </div>
  </section>
</template>
