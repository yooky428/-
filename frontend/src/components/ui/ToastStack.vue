<script setup lang="ts">
import { useToastStore } from '@/stores/toasts'
import AppIcon from '@/components/ui/AppIcon.vue'

const toasts = useToastStore()
</script>

<template>
  <Teleport to="body">
    <div class="toast-stack" aria-live="polite" aria-atomic="false">
      <TransitionGroup name="toast">
        <div
          v-for="toast in toasts.items"
          :key="toast.id"
          :class="['toast', `toast-${toast.kind}`]"
        >
          <span class="toast-icon">
            <AppIcon
              :name="
                toast.kind === 'success' ? 'check' : toast.kind === 'error' ? 'alert' : 'spark'
              "
              :size="16"
            />
          </span>
          <span class="toast-text">{{ toast.message }}</span>
          <button
            type="button"
            class="toast-close"
            aria-label="关闭提示"
            @click="toasts.remove(toast.id)"
          >
            <AppIcon name="close" :size="14" />
          </button>
        </div>
      </TransitionGroup>
    </div>
  </Teleport>
</template>
