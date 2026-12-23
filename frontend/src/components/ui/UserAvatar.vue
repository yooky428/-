<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import { getAvatarPreset, getCustomAvatarUrl } from '@/app/avatars'
import AppIcon from '@/components/ui/AppIcon.vue'

const props = withDefaults(
  defineProps<{
    name?: string
    avatarKey?: string | null
    /** 用于本地文件预览或其它临时图片，优先级高于 avatarKey。 */
    avatarUrl?: string | null
    size?: 'xs' | 'sm' | 'md' | 'lg' | 'xl'
  }>(),
  {
    name: '',
    avatarKey: null,
    avatarUrl: null,
    size: 'md',
  },
)

const ICON_SIZES = { xs: 11, sm: 14, md: 17, lg: 23, xl: 34 } as const

const imageFailed = ref(false)
const imageUrl = computed(() => props.avatarUrl || getCustomAvatarUrl(props.avatarKey))
const preset = computed(() => (imageUrl.value ? null : getAvatarPreset(props.avatarKey)))
const initial = computed(() => props.name.trim().slice(0, 1).toUpperCase() || '?')
const iconSize = computed(() => ICON_SIZES[props.size])

watch(imageUrl, () => {
  imageFailed.value = false
})
</script>

<template>
  <span
    :class="['u-avatar', `u-avatar-${size}`]"
    :style="preset ? { background: preset.gradient } : undefined"
    aria-hidden="true"
  >
    <img
      v-if="imageUrl && !imageFailed"
      :src="imageUrl"
      alt=""
      class="u-avatar-image"
      decoding="async"
      @error="imageFailed = true"
    />
    <AppIcon v-else-if="preset" :name="preset.icon" :size="iconSize" />
    <template v-else>{{ initial }}</template>
  </span>
</template>
