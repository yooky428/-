<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { apiClient, errorMessage, isApiError } from '@/api'
import AppButton from '@/components/ui/AppButton.vue'
import AppIcon from '@/components/ui/AppIcon.vue'
import { useAuthStore, type RecentAccount } from '@/stores/auth'
import { useThemeStore } from '@/stores/theme'
import type { CaptchaResult } from '@/types/auth'

type LoginMode = 'email' | 'phone'

const auth = useAuthStore()
const theme = useThemeStore()
const route = useRoute()
const router = useRouter()

const form = reactive({ account: '', password: '', captchaCode: '' })
const loginMode = ref<LoginMode>('email')
const captcha = ref<CaptchaResult | null>(null)
const captchaLoading = ref(false)
const loading = ref(false)
const error = ref('')
const showPassword = ref(false)
const recentOpen = ref(false)
// 选中最近账号的记住登录令牌后，隐藏密码栏，仅凭验证码快速切换。
const selectedToken = ref('')

function safeRedirect(): string {
  const redirect = route.query.redirect
  if (typeof redirect === 'string' && redirect.startsWith('/') && !redirect.startsWith('//')) {
    return redirect
  }
  return `/${theme.preferences.defaultPage}`
}

async function loadCaptcha(silent = false): Promise<void> {
  if (auth.isMock) return
  captchaLoading.value = true
  try {
    captcha.value = await apiClient.get<CaptchaResult>('/auth/captcha', {
      skipAuthRefresh: true,
    })
    form.captchaCode = ''
  } catch (cause) {
    captcha.value = null
    if (!silent) {
      error.value = errorMessage(cause, '验证码加载失败，请点击图片重试')
    }
  } finally {
    captchaLoading.value = false
  }
}

function switchMode(mode: LoginMode): void {
  if (loginMode.value === mode) return
  loginMode.value = mode
  form.account = ''
  form.captchaCode = ''
  selectedToken.value = ''
  error.value = ''
}

function usePassword(): void {
  selectedToken.value = ''
  error.value = ''
}

function onAccountInput(): void {
  if (!selectedToken.value) return
  selectedToken.value = ''
  error.value = ''
}

function applyRecentAccount(item: RecentAccount): void {
  loginMode.value = item.account.includes('@') ? 'email' : 'phone'
  form.account = item.account
  form.password = ''
  form.captchaCode = ''
  selectedToken.value = item.rememberToken
  error.value = ''
}

function clearRecent(): void {
  auth.clearRecentAccounts()
  form.account = ''
  form.password = ''
  form.captchaCode = ''
  selectedToken.value = ''
  error.value = ''
}

function maskAccount(account: string): string {
  if (account.includes('@')) {
    const [name = '', domain = ''] = account.split('@')
    if (!domain) return account
    const head = name.slice(0, 1)
    const tail = name.length > 2 ? name.slice(-1) : ''
    return `${head}***${tail}@${domain}`
  }
  return account.length >= 7 ? `${account.slice(0, 3)}****${account.slice(-4)}` : account
}

async function submit(): Promise<void> {
  error.value = ''
  if (!form.account.trim()) {
    error.value = loginMode.value === 'email' ? '请输入邮箱' : '请输入手机号'
    return
  }
  if (!selectedToken.value && !auth.isMock && !form.password) {
    error.value = '请输入密码'
    return
  }
  if (!auth.isMock && !form.captchaCode.trim()) {
    error.value = '请输入验证码'
    return
  }
  if (!auth.isMock && !captcha.value) {
    error.value = '验证码已失效，请刷新后重试'
    await loadCaptcha()
    return
  }

  loading.value = true
  try {
    if (selectedToken.value) {
      await auth.switchAccount({
        rememberToken: selectedToken.value,
        captchaId: captcha.value?.captcha_id ?? '',
        captchaCode: form.captchaCode.trim(),
      })
    } else {
      await auth.login({
        account: form.account.trim(),
        password: form.password,
        captcha_id: captcha.value?.captcha_id ?? '',
        captcha_code: form.captchaCode.trim(),
      })
    }
    await router.replace(safeRedirect())
  } catch (cause) {
    if (isApiError(cause) && cause.code === 'REMEMBER_TOKEN_INVALID') {
      // 服务端令牌已过期或被撤销：回退到密码登录。
      selectedToken.value = ''
      error.value = '记住登录已失效，请输入密码重新登录'
    } else {
      error.value = errorMessage(
        cause,
        selectedToken.value ? '快速登录失败，请改用密码登录' : '登录失败，请检查账号和密码',
      )
    }
    // 验证码一次有效，失败后必须换一张。
    if (!auth.isMock) void loadCaptcha(true)
  } finally {
    loading.value = false
  }
}

function toggleTheme(): void {
  theme.setTheme(theme.effectiveTheme === 'dark' ? 'light' : 'dark')
}

onMounted(() => {
  if (auth.isAuthenticated) {
    void router.replace(safeRedirect())
    return
  }
  // 回填最近使用的账号，并使用服务端记住登录令牌快速进入。
  const remembered = auth.recentAccounts[0]
  if (remembered) {
    applyRecentAccount(remembered)
  }
  void loadCaptcha()
})
</script>

<template>
  <div class="login-page">
    <section class="login-hero">
      <span class="hero-grid-light" aria-hidden="true" />
      <div class="hero-top">
        <div class="brand brand-lg">
          <span class="brand-mark"><AppIcon name="spark" :size="22" /></span>
          <span class="brand-text"><strong>知航</strong><span>企业知识工单助手</span></span>
        </div>
        <span class="demo-pill dark"><span class="pulse-dot" />企业知识助手</span>
      </div>

      <div class="hero-copy">
        <p class="eyebrow">Knowledge-grounded support</p>
        <h1>让每一次提问<br /><em>都有据可查</em></h1>
        <p class="hero-sub">
          从文档检索、证据判断，到低置信转工单，支持权限隔离与章节级引用的企业知识闭环。
        </p>
        <div class="hero-points">
          <span><AppIcon name="check" :size="14" /> 原文引用</span>
          <span><AppIcon name="shield" :size="14" /> 权限隔离</span>
          <span><AppIcon name="ticket" :size="14" /> 低置信转人工</span>
        </div>
      </div>

      <div class="hero-preview">
        <div class="preview-window">
          <div class="preview-top">
            <span class="preview-dots"><i /><i /><i /></span>
            <span class="preview-title"><AppIcon name="spark" :size="14" /> 知识助手</span>
            <span class="preview-badge">有据回答</span>
          </div>
          <div class="preview-q">测试环境部署失败，服务起不来怎么办？</div>
          <div class="preview-a">
            先确认 8080 端口是否被占用，再检查数据库迁移是否执行。容器反复重启时，查看
            <code>logs/app.log</code> 的第一条 ERROR。
          </div>
          <div class="preview-cite">
            <span class="preview-cite-icon">PDF</span>
            <span class="preview-cite-main">
              <strong>产品部署手册</strong>
              <span>3. 服务启动 · 第 26 页</span>
            </span>
          </div>
          <div class="preview-foot">
            <span><AppIcon name="check" :size="13" /> 引用 2 个片段</span>
            <span>产品使用手册</span>
          </div>
        </div>
      </div>

      <div class="hero-foot">公开文档 / 自编手册 / 合成工单 · 演示数据</div>
    </section>

    <section class="login-panel">
      <button
        type="button"
        class="icon-btn login-theme-toggle"
        aria-label="切换主题"
        @click="toggleTheme"
      >
        <AppIcon :name="theme.effectiveTheme === 'dark' ? 'sun' : 'moon'" :size="18" />
      </button>

      <form class="login-card" @submit.prevent="submit">
        <div class="login-card-head">
          <div>
            <p class="eyebrow indigo">Welcome back</p>
            <h2>登录工作台</h2>
          </div>
          <span class="beta-pill login-security-pill">
            <AppIcon name="shield" :size="12" />
            企业内网
          </span>
        </div>
        <p class="login-sub">使用企业邮箱或手机号登录，访问你有权限的知识库与工单。</p>

        <div class="login-tabs" role="tablist" aria-label="登录方式">
          <button
            type="button"
            class="login-tab"
            :class="{ active: loginMode === 'email' }"
            role="tab"
            :aria-selected="loginMode === 'email'"
            @click="switchMode('email')"
          >
            <AppIcon name="mail" :size="14" />
            邮箱登录
          </button>
          <button
            type="button"
            class="login-tab"
            :class="{ active: loginMode === 'phone' }"
            role="tab"
            :aria-selected="loginMode === 'phone'"
            @click="switchMode('phone')"
          >
            <AppIcon name="phone" :size="14" />
            手机号登录
          </button>
        </div>

        <div v-if="auth.recentAccounts.length" class="login-recent">
          <div class="login-recent-head">
            <button
              type="button"
              class="login-recent-toggle"
              :aria-expanded="recentOpen"
              aria-controls="login-recent-list"
              @click="recentOpen = !recentOpen"
            >
              <AppIcon
                name="chevronRight"
                :size="13"
                class="login-recent-chevron"
                :class="{ open: recentOpen }"
              />
              <span>最近登录</span>
              <span class="login-recent-count">{{ auth.recentAccounts.length }}</span>
            </button>
            <button v-if="recentOpen" type="button" class="login-recent-clear" @click="clearRecent">
              清空
            </button>
          </div>
          <div v-show="recentOpen" id="login-recent-list" class="login-recent-list">
            <button
              v-for="item in auth.recentAccounts"
              :key="item.key"
              type="button"
              class="login-recent-chip"
              :class="{ active: selectedToken === item.rememberToken }"
              :title="`使用 ${item.account} 登录`"
              @click="applyRecentAccount(item)"
            >
              <span class="login-recent-avatar">{{ item.name.slice(0, 1) || '?' }}</span>
              <span class="login-recent-text">
                <strong>{{ item.name }}</strong>
                <span>{{ maskAccount(item.account) }}</span>
              </span>
            </button>
          </div>
        </div>

        <div class="field login-field">
          <label for="login-account">{{ loginMode === 'email' ? '邮箱' : '手机号' }}</label>
          <div class="login-input">
            <AppIcon
              :name="loginMode === 'email' ? 'mail' : 'phone'"
              :size="16"
              class="login-input-icon"
            />
            <input
              id="login-account"
              v-model.trim="form.account"
              :type="loginMode === 'email' ? 'email' : 'tel'"
              :inputmode="loginMode === 'email' ? 'email' : 'numeric'"
              :maxlength="loginMode === 'phone' ? 11 : undefined"
              name="account"
              autocomplete="username"
              :placeholder="loginMode === 'email' ? 'name@company.com' : '请输入 11 位手机号'"
              required
              @input="onAccountInput"
            />
          </div>
        </div>

        <div v-if="!selectedToken" class="field login-field">
          <label for="login-password">密码</label>
          <div class="login-input">
            <AppIcon name="lock" :size="16" class="login-input-icon" />
            <input
              id="login-password"
              v-model="form.password"
              :type="showPassword ? 'text' : 'password'"
              name="password"
              autocomplete="current-password"
              placeholder="请输入密码"
              required
            />
            <button
              type="button"
              class="login-input-action"
              :aria-label="showPassword ? '隐藏密码' : '显示密码'"
              :title="showPassword ? '隐藏密码' : '显示密码'"
              @click="showPassword = !showPassword"
            >
              <AppIcon :name="showPassword ? 'eyeOff' : 'eye'" :size="16" />
            </button>
          </div>
        </div>

        <div v-else class="login-remember-tip">
          <AppIcon name="shield" :size="15" />
          <span>已记住此账号，输入验证码即可直接登录。</span>
          <button type="button" class="login-link" @click="usePassword">改用密码</button>
        </div>

        <div v-if="!auth.isMock" class="field login-field">
          <label for="login-captcha">验证码</label>
          <div class="login-captcha-row">
            <div class="login-input">
              <AppIcon name="shield" :size="16" class="login-input-icon" />
              <input
                id="login-captcha"
                v-model.trim="form.captchaCode"
                type="text"
                name="captcha"
                inputmode="text"
                autocomplete="off"
                autocapitalize="characters"
                spellcheck="false"
                maxlength="4"
                placeholder="请输入验证码"
                required
              />
            </div>
            <button
              type="button"
              class="login-captcha"
              :class="{ loading: captchaLoading }"
              :disabled="captchaLoading"
              :aria-label="captcha ? '刷新验证码' : '加载验证码'"
              title="点击刷新验证码"
              @click="loadCaptcha()"
            >
              <img v-if="captcha" :src="captcha.image" alt="图形验证码" />
              <span v-else class="login-captcha-placeholder">
                {{ captchaLoading ? '加载中…' : '点击重试' }}
              </span>
            </button>
          </div>
        </div>

        <p v-if="error" class="form-error" role="alert">
          <AppIcon name="alert" :size="15" />
          {{ error }}
        </p>

        <AppButton type="submit" variant="primary" size="lg" block :loading="loading">
          {{ loading ? '正在登录…' : selectedToken ? '快速进入工作台' : '进入工作台' }}
          <AppIcon v-if="!loading" name="arrowRight" :size="16" />
        </AppButton>

        <p v-if="auth.isMock" class="login-note mock-note">
          <AppIcon name="alert" :size="14" />
          开发预览：已开启 VITE_AUTH_MOCK，任意邮箱和密码可进入壳层，不会请求后端。
        </p>
        <p v-else class="login-note">
          <AppIcon name="lock" :size="13" />
          密码不会保存在浏览器；最近账号使用服务端记住登录令牌，可随时在最近登录中清空。
        </p>
      </form>
    </section>
  </div>
</template>
