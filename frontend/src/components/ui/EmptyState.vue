<script setup lang="ts">
import AppIcon from '@/components/ui/AppIcon.vue'
import type { IconName } from '@/components/ui/icons'

withDefaults(
  defineProps<{
    title: string
    description?: string
    icon?: IconName
    compact?: boolean
  }>(),
  { description: '', icon: 'inbox', compact: false },
)
</script>

<template>
  <div :class="['empty-state', { compact }]">
    <span class="empty-state-icon">
      <AppIcon :name="icon" :size="compact ? 20 : 24" />
    </span>
    <strong>{{ title }}</strong>
    <p v-if="description">{{ description }}</p>
    <slot />
  </div>
</template>
