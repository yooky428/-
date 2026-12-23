<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import { errorMessage } from '@/api'
import { AVATAR_PRESETS, isCustomAvatar } from '@/app/avatars'
import AppIcon from '@/components/ui/AppIcon.vue'
import type { IconName } from '@/components/ui/icons'
import UserAvatar from '@/components/ui/UserAvatar.vue'
import { useAuthStore } from '@/stores/auth'
import {
  useThemeStore,
  type AccentColor,
  type BackgroundTone,
  type DefaultPage,
  type ThemeMode,
} from '@/stores/theme'
import { useToastStore } from '@/stores/toasts'
import type { AvatarKey, AvatarValue } from '@/types/auth'

type AvatarChoice = 'initial' | 'preset' | 'custom'

const MAX_AVATAR_BYTES = 5 * 1024 * 1024
const SUPPORTED_AVATAR_TYPES = new Set(['image/jpeg', 'image/png', 'image/webp'])

const router = useRouter()
const theme = useThemeStore()
const auth = useAuthStore()
const toasts = useToastStore()

const profileName = ref('')
const profileAvatar = ref<AvatarValue | null>(null)
const profileChoice = ref<AvatarChoice>('initial')
const profilePending = ref(false)
const profileError = ref('')
const avatarFileInput = ref<HTMLInputElement | null>(null)
const pendingAvatarFile = ref<File | null>(null)
const pendingAvatarUrl = ref<string | null>(null)

const currentPassword = ref('')
const newPassword = ref('')
const confirmPassword = ref('')
const passwordPending = ref(false)
const passwordError = ref('')

const passwordSubmitDisabled = computed(
  () =>
    passwordPending.value ||
    !currentPassword.value ||
    newPassword.value.length < 8 ||
    newPassword.value !== confirmPassword.value,
)

const profilePreviewName = computed(
  () => profileName.value.trim() || auth.user?.name || '未登录用户',
)
const serverAvatarChoice = computed<AvatarChoice>(() => {
  const avatarKey = auth.user?.avatar_key
  if (!avatarKey) return 'initial'
  return isCustomAvatar(avatarKey) ? 'custom' : 'preset'
})
const profileDirty = computed(() => {
  if (!auth.user) return false
  if (pendingAvatarFile.value) return true
  return (
    profileName.value.trim() !== auth.user.name ||
    profileChoice.value !== serverAvatarChoice.value ||
    profileAvatar.value !== auth.user.avatar_key
  )
})
const profileSaveDisabled = computed(
  () => profilePending.value || !profileDirty.value || !profileName.value.trim(),
)
const avatarUploadLabel = computed(() => {
  if (profileChoice.value !== 'custom') return '上传照片'
  return pendingAvatarFile.value ? '待保存' : '更换照片'
})

function revokePendingAvatar(): void {
  if (pendingAvatarUrl.value) URL.revokeObjectURL(pendingAvatarUrl.value)
  pendingAvatarUrl.value = null
  pendingAvatarFile.value = null
}

watch(
  () => [auth.user?.name, auth.user?.avatar_key] as const,
  ([name, avatarKey]) => {
    profileName.value = name ?? ''
    profileAvatar.value = avatarKey ?? null
    if (!avatarKey) profileChoice.value = 'initial'
    else profileChoice.value = isCustomAvatar(avatarKey) ? 'custom' : 'preset'
    revokePendingAvatar()
    profileError.value = ''
  },
  { immediate: true },
)

onBeforeUnmount(revokePendingAvatar)

function selectAvatar(avatarKey: AvatarKey | null): void {
  revokePendingAvatar()
  profileAvatar.value = avatarKey
  profileChoice.value = avatarKey ? 'preset' : 'initial'
  profileError.value = ''
}

function openAvatarPicker(): void {
  avatarFileInput.value?.click()
}

function isSupportedAvatarFile(file: File): boolean {
  return (
    SUPPORTED_AVATAR_TYPES.has(file.type.toLowerCase()) || /\.(jpe?g|png|webp)$/i.test(file.name)
  )
}

function handleAvatarFile(event: Event): void {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0] ?? null
  input.value = ''
  if (!file) return

  if (!isSupportedAvatarFile(file)) {
    profileError.value = '仅支持 JPG、PNG、WebP 格式的图片'
    return
  }
  if (file.size > MAX_AVATAR_BYTES) {
    profileError.value = '图片大小不能超过 5 MB'
    return
  }

  revokePendingAvatar()
  pendingAvatarFile.value = file
  pendingAvatarUrl.value = URL.createObjectURL(file)
  profileAvatar.value = null
  profileChoice.value = 'custom'
  profileError.value = ''
}

async function saveProfile(): Promise<void> {
  const name = profileName.value.trim()
  if (!name) {
    profileError.value = '请输入显示名称'
    return
  }
  if (name.length > 80) {
    profileError.value = '显示名称不能超过 80 个字符'
    return
  }
  if (!profileDirty.value) return

  profilePending.value = true
  profileError.value = ''
  let avatarUploaded = false
  try {
    const nameChanged = name !== auth.user?.name
    if (pendingAvatarFile.value) {
      await auth.uploadAvatar(pendingAvatarFile.value)
      avatarUploaded = true
      if (nameChanged) await auth.updateProfile({ name })
    } else if (profileChoice.value === 'custom') {
      // 自定义头像已保存在服务端，只更新可能变化的昵称。
      if (nameChanged) await auth.updateProfile({ name })
    } else if (profileChoice.value === 'initial') {
      await auth.updateProfile({ name, avatar_key: null })
    } else {
      await auth.updateProfile({ name, avatar_key: profileAvatar.value as AvatarKey })
    }
    toasts.success('个人资料已更新')
  } catch (error) {
    const message = errorMessage(error, '个人资料保存失败')
    profileError.value = avatarUploaded ? `头像已更新，但资料保存失败：${message}` : message
  } finally {
    profilePending.value = false
  }
}

async function changePassword(): Promise<void> {
  passwordError.value = ''
  if (!currentPassword.value) {
    passwordError.value = '请输入当前密码'
    return
  }
  if (newPassword.value.length < 8) {
    passwordError.value = '新密码至少需要 8 位'
    return
  }
  if (newPassword.value !== confirmPassword.value) {
    passwordError.value = '两次输入的新密码不一致'
    return
  }
  if (newPassword.value === currentPassword.value) {
    passwordError.value = '新密码不能与当前密码相同'
    return
  }
  passwordPending.value = true
  try {
    await auth.changePassword(currentPassword.value, newPassword.value)
    toasts.success('密码已修改，请重新登录')
    await router.push('/login')
  } catch (error) {
    passwordError.value = errorMessage(error, '密码修改失败')
  } finally {
    passwordPending.value = false
  }
}

const roleTips = computed<string[]>(() => {
  const tips: string[] = []
  if (auth.hasAnyRole('kb_admin', 'global_admin')) {
    tips.push('你可以在「知识运营」维护知识库、成员与文档；文档解析成功后才会进入检索范围。')
  }
  if (auth.hasRole('agent') || auth.can('ticket_reply')) {
    tips.push('你可以在「工单中心」回复用户；内部备注仅团队可见，不会发送给用户。')
  }
  if (auth.can('account_manage')) {
    tips.push('你可以在「账号与角色」创建账号、分配全局角色；知识库成员关系在知识库页维护。')
  }
  if (auth.hasAnyRole('agent', 'kb_admin', 'global_admin')) {
    tips.push('「反馈洞察」汇总了用户评价，可用于发现知识缺口和常见问题。')
  }
  if (!tips.length) {
    tips.push('如果检索范围里没有你需要的资料，请联系知识库管理员开通对应知识库的访问权限。')
  }
  return tips
})

const themeOptions: { value: ThemeMode; label: string; hint: string; icon: IconName }[] = [
  { value: 'light', label: '浅色', hint: '始终使用浅色主题', icon: 'sun' },
  { value: 'dark', label: '深色', hint: '始终使用深色主题', icon: 'moon' },
  { value: 'system', label: '跟随系统', hint: '随系统外观实时切换', icon: 'monitor' },
]

const backgroundOptions: { value: BackgroundTone; label: string; color: string }[] = [
  { value: 'cloud', label: '云白', color: '#f5f6fa' },
  { value: 'mist', label: '雾灰', color: '#eceff4' },
  { value: 'sky', label: '天蓝', color: '#edf3ff' },
  { value: 'warm', label: '暖沙', color: '#f7f2ea' },
]

const accentOptions: { value: AccentColor; label: string; color: string }[] = [
  { value: 'indigo', label: '靛蓝', color: '#4f46e5' },
  { value: 'blue', label: '科技蓝', color: '#2563eb' },
  { value: 'teal', label: '青碧', color: '#0f766e' },
  { value: 'violet', label: '紫罗兰', color: '#7c3aed' },
]

const pageOptions: { value: DefaultPage; label: string }[] = [
  { value: 'home', label: '首页工作台' },
  { value: 'qa', label: '知识问答' },
  { value: 'tickets', label: '工单中心' },
  { value: 'history', label: '问答历史' },
]

function reset(): void {
  theme.reset()
  toasts.success('已恢复默认偏好')
}
</script>

<template>
  <div class="stack-lg settings-page">
    <section class="card profile-card">
      <div class="card-head">
        <div>
          <p class="eyebrow">Profile</p>
          <h3>个人资料</h3>
        </div>
        <span class="badge badge-soft">{{ auth.roleLabel }}</span>
      </div>

      <div class="profile-editor">
        <div class="profile-preview">
          <UserAvatar
            :name="profilePreviewName"
            :avatar-key="profileAvatar"
            :avatar-url="pendingAvatarUrl"
            size="xl"
          />
          <div class="profile-preview-main">
            <strong>{{ profilePreviewName }}</strong>
            <span>{{ auth.user?.email }}</span>
            <div class="profile-preview-tags">
              <span class="mini-tag soft">{{ auth.roleLabel }}</span>
              <span class="micro-text">头像与名字会同步显示在导航和协作页面</span>
            </div>
          </div>
        </div>

        <div class="profile-form">
          <label class="field">
            <span>显示名称</span>
            <input
              v-model="profileName"
              maxlength="80"
              placeholder="输入你的名字"
              @keydown.enter.prevent="saveProfile"
            />
          </label>

          <div class="field">
            <span>选择头像</span>
            <div class="avatar-picker">
              <button
                type="button"
                :class="['avatar-choice', { selected: profileChoice === 'initial' }]"
                :aria-pressed="profileChoice === 'initial'"
                @click="selectAvatar(null)"
              >
                <UserAvatar :name="profilePreviewName" size="md" />
                <span>姓名首字</span>
                <span v-if="profileChoice === 'initial'" class="avatar-choice-check">
                  <AppIcon name="check" :size="10" />
                </span>
              </button>
              <button
                v-for="preset in AVATAR_PRESETS"
                :key="preset.key"
                type="button"
                :class="[
                  'avatar-choice',
                  { selected: profileChoice === 'preset' && profileAvatar === preset.key },
                ]"
                :aria-pressed="profileChoice === 'preset' && profileAvatar === preset.key"
                :title="preset.label"
                @click="selectAvatar(preset.key)"
              >
                <UserAvatar :name="profilePreviewName" :avatar-key="preset.key" size="md" />
                <span>{{ preset.label }}</span>
                <span
                  v-if="profileChoice === 'preset' && profileAvatar === preset.key"
                  class="avatar-choice-check"
                >
                  <AppIcon name="check" :size="10" />
                </span>
              </button>
              <button
                type="button"
                :class="[
                  'avatar-choice',
                  'avatar-upload',
                  { selected: profileChoice === 'custom' },
                ]"
                :aria-pressed="profileChoice === 'custom'"
                title="上传自定义头像"
                @click="openAvatarPicker"
              >
                <UserAvatar
                  v-if="profileChoice === 'custom'"
                  :name="profilePreviewName"
                  :avatar-key="profileAvatar"
                  :avatar-url="pendingAvatarUrl"
                  size="md"
                />
                <span v-else class="avatar-upload-icon">
                  <AppIcon name="upload" :size="17" />
                </span>
                <span>{{ avatarUploadLabel }}</span>
                <span v-if="profileChoice === 'custom'" class="avatar-choice-check">
                  <AppIcon name="check" :size="10" />
                </span>
              </button>
              <input
                ref="avatarFileInput"
                class="visually-hidden"
                type="file"
                accept="image/jpeg,image/png,image/webp"
                @change="handleAvatarFile"
              />
            </div>
            <p class="micro-text avatar-help">
              支持 JPG、PNG、WebP，最大 5 MB；上传后会自动裁剪为正方形并使用安全格式重新编码。
            </p>
          </div>

          <p v-if="profileError" class="field-error">{{ profileError }}</p>

          <div class="profile-actions">
            <span class="micro-text">支持 1–80 个字符，保存后立即生效。</span>
            <button
              type="button"
              class="btn btn-primary btn-md"
              :disabled="profileSaveDisabled"
              @click="saveProfile"
            >
              <AppIcon name="check" :size="15" />
              {{ profilePending ? '保存中…' : '保存资料' }}
            </button>
          </div>
        </div>
      </div>
    </section>

    <section class="card about-card">
      <div class="card-head">
        <div>
          <p class="eyebrow">About</p>
          <h3>关于系统</h3>
        </div>
        <span class="badge badge-soft">新手必读</span>
      </div>

      <div class="about-intro-row">
        <p class="about-intro">
          知航是内部知识库问答与协作平台：它会先在你可访问的知识库中检索资料，再生成带引用的回答；
          当 AI 无法解决时，可以转人工工单继续跟进。第一次使用，按下面四步开始即可。
        </p>
        <RouterLink to="/qa" class="btn btn-primary btn-sm about-cta">
          开始第一次提问
          <AppIcon name="arrowRight" :size="14" />
        </RouterLink>
      </div>

      <div class="guide-grid">
        <article class="guide-step">
          <span class="guide-step-index">1</span>
          <div class="guide-step-body">
            <div class="guide-step-title">
              <AppIcon name="chat" :size="15" />
              <strong>描述问题并提问</strong>
              <RouterLink to="/qa" class="guide-step-link">
                去知识问答
                <AppIcon name="arrowRight" :size="12" />
              </RouterLink>
            </div>
            <p>
              在「知识问答」中说明背景、现象和期望结果，越具体越好。不同主题可以新建会话，历史会话会自动保存。
            </p>
          </div>
        </article>

        <article class="guide-step">
          <span class="guide-step-index">2</span>
          <div class="guide-step-body">
            <div class="guide-step-title">
              <AppIcon name="book" :size="15" />
              <strong>核对引用并反馈</strong>
            </div>
            <p>
              回答下方会列出引用来源，点击可核对原文、章节或页码。觉得有用点「有帮助」；不准确点「没帮助」并补充原因。
            </p>
          </div>
        </article>

        <article class="guide-step">
          <span class="guide-step-index">3</span>
          <div class="guide-step-body">
            <div class="guide-step-title">
              <AppIcon name="ticket" :size="15" />
              <strong>解决不了就转人工</strong>
              <RouterLink to="/tickets" class="guide-step-link">
                去工单中心
                <AppIcon name="arrowRight" :size="12" />
              </RouterLink>
            </div>
            <p>
              AI
              拒答、资料不足或涉及账号权限时，点击回答下方「转人工」，也可以在工单中心新建工单并跟进客服回复。
            </p>
          </div>
        </article>

        <article class="guide-step">
          <span class="guide-step-index">4</span>
          <div class="guide-step-body">
            <div class="guide-step-title">
              <AppIcon name="history" :size="15" />
              <strong>回看记录与调整偏好</strong>
              <RouterLink to="/history" class="guide-step-link">
                去问答历史
                <AppIcon name="arrowRight" :size="12" />
              </RouterLink>
            </div>
            <p>
              每次问答都会进入「问答历史」，可按问题搜索并查看当时的引用快照；主题、默认页、头像和昵称可在本页调整。
            </p>
          </div>
        </article>
      </div>

      <div class="about-role">
        <div class="about-role-head">
          <span>当前身份</span>
          <strong>{{ auth.roleLabel }}</strong>
          <span class="micro-text">可访问 {{ auth.knowledgeBases.length }} 个知识库</span>
        </div>
        <ul class="about-tips">
          <li v-for="tip in roleTips" :key="tip">{{ tip }}</li>
        </ul>
      </div>

      <div class="faq-list">
        <details class="faq-item">
          <summary>
            <span>为什么回答会提示资料不足或拒答？</span>
            <AppIcon name="chevronRight" :size="14" class="faq-chevron" />
          </summary>
          <p>
            说明当前可访问的知识库里没有找到足够依据。可以补充问题背景、换用更具体的关键词，或直接转人工确认。
          </p>
        </details>
        <details class="faq-item">
          <summary>
            <span>遇到什么问题应该转人工？</span>
            <AppIcon name="chevronRight" :size="14" class="faq-chevron" />
          </summary>
          <p>
            涉及账号权限、业务例外、需要操作后台、AI
            拒答，或者答案缺少关键步骤时，建议转人工工单，由客服继续处理。
          </p>
        </details>
        <details class="faq-item">
          <summary>
            <span>为什么我看不到某个知识库？</span>
            <AppIcon name="chevronRight" :size="14" class="faq-chevron" />
          </summary>
          <p>
            知识库按成员关系授权。如果检索范围缺少需要的知识库，请联系对应知识库管理员把你加入成员列表。
          </p>
        </details>
        <details class="faq-item">
          <summary>
            <span>主题、头像和昵称分别保存在哪里？</span>
            <AppIcon name="chevronRight" :size="14" class="faq-chevron" />
          </summary>
          <p>
            主题、背景色和默认页保存在当前浏览器；昵称、头像和问答记录保存在服务端，换设备登录后仍会保留。
          </p>
        </details>
      </div>
    </section>

    <section class="card">
      <div class="card-head">
        <div>
          <p class="eyebrow">Appearance</p>
          <h3>主题外观</h3>
        </div>
        <span class="badge badge-soft">保存在本机</span>
      </div>
      <div class="option-grid">
        <button
          v-for="option in themeOptions"
          :key="option.value"
          type="button"
          :class="['option-card', { selected: theme.preferences.theme === option.value }]"
          @click="theme.setTheme(option.value)"
        >
          <span class="option-icon"><AppIcon :name="option.icon" :size="19" /></span>
          <strong>{{ option.label }}</strong>
          <span>{{ option.hint }}</span>
          <span class="radio-dot" />
        </button>
      </div>
    </section>

    <section class="card">
      <div class="card-head">
        <div>
          <p class="eyebrow">Background</p>
          <h3>背景色调</h3>
        </div>
      </div>
      <div class="swatch-row">
        <button
          v-for="option in backgroundOptions"
          :key="option.value"
          type="button"
          :class="['swatch-card', { selected: theme.preferences.background === option.value }]"
          @click="theme.setBackground(option.value)"
        >
          <span class="swatch" :style="{ background: option.color }" />
          <span>{{ option.label }}</span>
          <AppIcon v-if="theme.preferences.background === option.value" name="check" :size="14" />
        </button>
      </div>
    </section>

    <section class="card">
      <div class="card-head">
        <div>
          <p class="eyebrow">Accent</p>
          <h3>主题色</h3>
        </div>
      </div>
      <div class="swatch-row">
        <button
          v-for="option in accentOptions"
          :key="option.value"
          type="button"
          :class="['swatch-card', { selected: theme.preferences.accent === option.value }]"
          @click="theme.setAccent(option.value)"
        >
          <span class="swatch swatch-round" :style="{ background: option.color }" />
          <span>{{ option.label }}</span>
          <AppIcon v-if="theme.preferences.accent === option.value" name="check" :size="14" />
        </button>
      </div>
    </section>

    <section class="card">
      <div class="card-head">
        <div>
          <p class="eyebrow">Behavior</p>
          <h3>交互与默认页</h3>
        </div>
      </div>

      <label class="toggle-row">
        <span>
          <strong>减少动效</strong>
          <span>关闭页面过渡与动画，适合对动效敏感的用户</span>
        </span>
        <input
          type="checkbox"
          :checked="theme.preferences.reduceMotion"
          @change="theme.setReduceMotion(($event.target as HTMLInputElement).checked)"
        />
      </label>

      <div class="field">
        <span>登录后默认进入</span>
        <select
          :value="theme.preferences.defaultPage"
          @change="theme.setDefaultPage(($event.target as HTMLSelectElement).value as DefaultPage)"
        >
          <option v-for="option in pageOptions" :key="option.value" :value="option.value">
            {{ option.label }}
          </option>
        </select>
      </div>

      <div class="settings-actions">
        <button type="button" class="btn btn-secondary btn-md" @click="reset">
          <AppIcon name="history" :size="15" />
          恢复默认设置
        </button>
      </div>
    </section>

    <section class="card">
      <div class="card-head">
        <div>
          <p class="eyebrow">Security</p>
          <h3>账号安全</h3>
        </div>
      </div>
      <p v-if="auth.isMock" class="field-error">演示模式不支持修改密码。</p>
      <template v-else>
        <div class="field">
          <span>当前密码</span>
          <input v-model="currentPassword" type="password" autocomplete="current-password" maxlength="128" />
        </div>
        <div class="field">
          <span>新密码</span>
          <input v-model="newPassword" type="password" autocomplete="new-password" maxlength="128" placeholder="至少 8 位" />
        </div>
        <div class="field">
          <span>确认新密码</span>
          <input v-model="confirmPassword" type="password" autocomplete="new-password" maxlength="128" />
        </div>
        <p v-if="passwordError" class="field-error">{{ passwordError }}</p>
        <div class="settings-actions">
          <button
            type="button"
            class="btn btn-primary btn-md"
            :disabled="passwordSubmitDisabled"
            @click="changePassword"
          >
            <AppIcon name="shield" :size="15" />
            修改密码
          </button>
        </div>
      </template>
    </section>
  </div>
</template>
