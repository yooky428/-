<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'

import { errorMessage } from '@/api'
import { accountsApi } from '@/api/accounts'
import AppDialog from '@/components/ui/AppDialog.vue'
import AppDrawer from '@/components/ui/AppDrawer.vue'
import AppIcon from '@/components/ui/AppIcon.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import UserAvatar from '@/components/ui/UserAvatar.vue'
import { useAuthStore } from '@/stores/auth'
import { useToastStore } from '@/stores/toasts'
import { ROLE_LABELS, ROLE_ORDER, type AccountDetail, type AccountItem } from '@/types/accounts'
import type { AccountStatus, RoleCode } from '@/types/auth'

const PAGE_SIZE = 20

const router = useRouter()
const auth = useAuthStore()
const toasts = useToastStore()

const loading = ref(false)
const items = ref<AccountItem[]>([])
const total = ref(0)
const page = ref(1)
const keyword = ref('')
const appliedKeyword = ref('')
const statusFilter = ref<AccountStatus | ''>('')
const roleFilter = ref<RoleCode | ''>('')
const metrics = reactive({ total: 0, active: 0, disabled: 0, globalAdmins: 0 })
const metricsLoading = ref(false)
const pendingStatusId = ref<number | null>(null)

const createOpen = ref(false)
const createPending = ref(false)
const createError = ref('')
const showCreatePassword = ref(false)
const createForm = reactive({
  name: '',
  email: '',
  password: '',
  roleCodes: ['user'] as RoleCode[],
})

const detailOpen = ref(false)
const detailLoading = ref(false)
const detail = ref<AccountDetail | null>(null)
const roleDraft = ref<RoleCode[]>([])
const rolesPending = ref(false)

const passwordOpen = ref(false)
const passwordTarget = ref<AccountItem | AccountDetail | null>(null)
const passwordPending = ref(false)
const passwordError = ref('')
const showPassword = ref(false)
const passwordForm = reactive({ newPassword: '', confirmPassword: '' })

const statusOpen = ref(false)
const statusTarget = ref<AccountItem | AccountDetail | null>(null)
const statusNext = ref<AccountStatus>('disabled')
const statusPending = ref(false)

const pageCount = computed(() => Math.max(1, Math.ceil(total.value / PAGE_SIZE)))
const activeFilters = computed(() =>
  Boolean(appliedKeyword.value || statusFilter.value || roleFilter.value),
)
const rolesDirty = computed(() => {
  if (!detail.value) return false
  const current = [...detail.value.roles].sort().join(',')
  const draft = [...roleDraft.value].sort().join(',')
  return current !== draft
})
const passwordTargetIsSelf = computed(() => Boolean(passwordTarget.value?.is_self))
const statusTargetIsSelf = computed(() => Boolean(statusTarget.value?.is_self))

function formatDate(value: string | null | undefined): string {
  if (!value) return '—'
  const date = new Date(/[zZ]$|[+-]\d\d:\d\d$/.test(value) ? value : `${value}Z`)
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(date)
}

function formatTime(value: string | null | undefined): string {
  if (!value) return '—'
  const date = new Date(/[zZ]$|[+-]\d\d:\d\d$/.test(value) ? value : `${value}Z`)
  return new Intl.DateTimeFormat('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date)
}

function roleLabel(role: RoleCode): string {
  return ROLE_LABELS[role] ?? role
}

function roleClass(role: RoleCode): string {
  return `role-${role.replace('_', '-')}`
}

function sortedRoles(roles: RoleCode[]): RoleCode[] {
  return [...roles].sort((a, b) => ROLE_ORDER.indexOf(a) - ROLE_ORDER.indexOf(b))
}

function buildQuery() {
  return {
    page: page.value,
    page_size: PAGE_SIZE,
    q: appliedKeyword.value,
    status: statusFilter.value,
    role_code: roleFilter.value,
  }
}

async function loadList(): Promise<void> {
  loading.value = true
  try {
    const data = await accountsApi.accounts(buildQuery())
    items.value = data.items
    total.value = data.total
    if (page.value > pageCount.value) {
      page.value = pageCount.value
      await loadList()
    }
  } catch (error) {
    toasts.error(errorMessage(error, '账号列表加载失败'))
  } finally {
    loading.value = false
  }
}

async function loadMetrics(): Promise<void> {
  metricsLoading.value = true
  try {
    const [all, active, disabled, admins] = await Promise.all([
      accountsApi.accounts({ page: 1, page_size: 1 }),
      accountsApi.accounts({ page: 1, page_size: 1, status: 'active' }),
      accountsApi.accounts({ page: 1, page_size: 1, status: 'disabled' }),
      accountsApi.accounts({
        page: 1,
        page_size: 1,
        status: 'active',
        role_code: 'global_admin',
      }),
    ])
    metrics.total = all.total
    metrics.active = active.total
    metrics.disabled = disabled.total
    metrics.globalAdmins = admins.total
  } catch {
    // 指标失败不影响主列表；保持上一次结果。
  } finally {
    metricsLoading.value = false
  }
}

async function refreshAll(): Promise<void> {
  await Promise.all([loadList(), loadMetrics()])
}

function applySearch(): void {
  appliedKeyword.value = keyword.value.trim()
  page.value = 1
  void loadList()
}

function setStatus(status: AccountStatus | ''): void {
  if (statusFilter.value === status) return
  statusFilter.value = status
  page.value = 1
  void loadList()
}

function setRole(role: RoleCode | ''): void {
  roleFilter.value = role
  page.value = 1
  void loadList()
}

function onRoleFilterChange(event: Event): void {
  const target = event.target as HTMLSelectElement
  setRole(target.value as RoleCode | '')
}

function resetFilters(): void {
  keyword.value = ''
  appliedKeyword.value = ''
  statusFilter.value = ''
  roleFilter.value = ''
  page.value = 1
  void loadList()
}

function changePage(next: number): void {
  if (next < 1 || next > pageCount.value || next === page.value) return
  page.value = next
  void loadList()
}

function toggleFormRole(role: RoleCode): void {
  if (createForm.roleCodes.includes(role)) {
    createForm.roleCodes = createForm.roleCodes.filter((item) => item !== role)
  } else {
    createForm.roleCodes = [...createForm.roleCodes, role]
  }
}

function openCreate(): void {
  createForm.name = ''
  createForm.email = ''
  createForm.password = ''
  createForm.roleCodes = ['user']
  createError.value = ''
  showCreatePassword.value = false
  createOpen.value = true
}

async function submitCreate(): Promise<void> {
  createError.value = ''
  if (!createForm.name.trim()) {
    createError.value = '请填写姓名'
    return
  }
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(createForm.email.trim())) {
    createError.value = '请填写有效的邮箱'
    return
  }
  if (createForm.password.length < 8) {
    createError.value = '初始密码至少 8 位'
    return
  }
  if (!createForm.roleCodes.length) {
    createError.value = '至少选择一个全局角色'
    return
  }
  createPending.value = true
  try {
    await accountsApi.createAccount({
      name: createForm.name.trim(),
      email: createForm.email.trim(),
      password: createForm.password,
      role_codes: createForm.roleCodes,
    })
    toasts.success('账号已创建，请将初始密码安全地告知对方')
    createOpen.value = false
    await refreshAll()
  } catch (error) {
    createError.value = errorMessage(error, '创建账号失败')
  } finally {
    createPending.value = false
  }
}

async function openDetail(accountId: number): Promise<void> {
  detailOpen.value = true
  detailLoading.value = true
  detail.value = null
  try {
    const data = await accountsApi.account(accountId)
    detail.value = data
    roleDraft.value = [...data.roles]
  } catch (error) {
    toasts.error(errorMessage(error, '账号详情加载失败'))
    closeDetail()
  } finally {
    detailLoading.value = false
  }
}

function closeDetail(): void {
  detailOpen.value = false
  detail.value = null
  roleDraft.value = []
}

function toggleDraftRole(role: RoleCode): void {
  if (roleDraft.value.includes(role)) {
    roleDraft.value = roleDraft.value.filter((item) => item !== role)
  } else {
    roleDraft.value = [...roleDraft.value, role]
  }
}

async function saveRoles(): Promise<void> {
  if (!detail.value || !rolesDirty.value) return
  if (!roleDraft.value.length) {
    toasts.error('至少保留一个全局角色')
    return
  }
  rolesPending.value = true
  try {
    const updated = await accountsApi.replaceRoles(detail.value.id, roleDraft.value)
    detail.value = updated
    roleDraft.value = [...updated.roles]
    toasts.success('全局角色已更新')
    await loadList()
    if (updated.is_self) {
      await auth.loadMe()
      if (!auth.can('account_manage')) {
        toasts.push('你的账号已失去账号管理权限')
        closeDetail()
        await router.replace('/home')
      }
    }
  } catch (error) {
    toasts.error(errorMessage(error, '角色更新失败'))
  } finally {
    rolesPending.value = false
  }
}

function openPasswordDialog(target: AccountItem | AccountDetail): void {
  passwordTarget.value = target
  passwordForm.newPassword = ''
  passwordForm.confirmPassword = ''
  passwordError.value = ''
  showPassword.value = false
  passwordOpen.value = true
}

async function submitPasswordReset(): Promise<void> {
  if (!passwordTarget.value) return
  passwordError.value = ''
  if (passwordForm.newPassword.length < 8) {
    passwordError.value = '新密码至少 8 位'
    return
  }
  if (passwordForm.newPassword !== passwordForm.confirmPassword) {
    passwordError.value = '两次输入的密码不一致'
    return
  }
  passwordPending.value = true
  try {
    await accountsApi.resetPassword(passwordTarget.value.id, passwordForm.newPassword)
    passwordOpen.value = false
    if (passwordTarget.value.is_self) {
      toasts.success('密码已重置，请使用新密码重新登录')
      await auth.logout()
      closeDetail()
      await router.replace('/login')
      return
    }
    toasts.success('密码已重置，该账号的已有会话已失效')
  } catch (error) {
    passwordError.value = errorMessage(error, '密码重置失败')
  } finally {
    passwordPending.value = false
  }
}

function openStatusDialog(target: AccountItem | AccountDetail, next: AccountStatus): void {
  statusTarget.value = target
  statusNext.value = next
  statusOpen.value = true
}

async function submitStatusChange(): Promise<void> {
  if (!statusTarget.value) return
  statusPending.value = true
  try {
    const updated = await accountsApi.updateStatus(statusTarget.value.id, statusNext.value)
    toasts.success(statusNext.value === 'active' ? '账号已启用' : '账号已禁用')
    statusOpen.value = false
    if (detail.value?.id === updated.id) {
      detail.value = updated
      roleDraft.value = [...updated.roles]
    }
    await refreshAll()
  } catch (error) {
    toasts.error(errorMessage(error, '账号状态更新失败'))
  } finally {
    statusPending.value = false
  }
}

async function quickToggleStatus(item: AccountItem): Promise<void> {
  const next: AccountStatus = item.status === 'active' ? 'disabled' : 'active'
  if (next === 'disabled' && item.is_self) {
    toasts.error('不能禁用当前登录账号')
    return
  }
  pendingStatusId.value = item.id
  try {
    await accountsApi.updateStatus(item.id, next)
    toasts.success(next === 'active' ? '账号已启用' : '账号已禁用')
    await refreshAll()
    if (detail.value?.id === item.id) {
      detail.value = await accountsApi.account(item.id)
      roleDraft.value = [...detail.value.roles]
    }
  } catch (error) {
    toasts.error(errorMessage(error, '账号状态更新失败'))
  } finally {
    pendingStatusId.value = null
  }
}

onMounted(() => {
  void refreshAll()
})
</script>

<template>
  <div class="page-stack">
    <div class="metric-grid">
      <div class="metric-card info">
        <span class="metric-icon"><AppIcon name="users" :size="18" /></span>
        <span class="metric-main">
          <strong>{{ metricsLoading ? '—' : metrics.total }}</strong>
          <span>全部账号</span>
        </span>
      </div>
      <div class="metric-card success">
        <span class="metric-icon"><AppIcon name="check" :size="18" /></span>
        <span class="metric-main">
          <strong>{{ metricsLoading ? '—' : metrics.active }}</strong>
          <span>已启用</span>
        </span>
      </div>
      <div class="metric-card danger">
        <span class="metric-icon"><AppIcon name="lock" :size="18" /></span>
        <span class="metric-main">
          <strong>{{ metricsLoading ? '—' : metrics.disabled }}</strong>
          <span>已禁用</span>
        </span>
      </div>
      <div class="metric-card warning">
        <span class="metric-icon"><AppIcon name="shield" :size="18" /></span>
        <span class="metric-main">
          <strong>{{ metricsLoading ? '—' : metrics.globalAdmins }}</strong>
          <span>启用中的全局管理员</span>
        </span>
      </div>
    </div>

    <div class="card toolbar">
      <div class="filter-chips">
        <button
          type="button"
          :class="['filter-chip', { active: statusFilter === '' }]"
          @click="setStatus('')"
        >
          全部账号
        </button>
        <button
          type="button"
          :class="['filter-chip', { active: statusFilter === 'active' }]"
          @click="setStatus('active')"
        >
          已启用
        </button>
        <button
          type="button"
          :class="['filter-chip', { active: statusFilter === 'disabled' }]"
          @click="setStatus('disabled')"
        >
          已禁用
        </button>
      </div>
      <div class="toolbar-right">
        <select
          class="select-sm"
          :value="roleFilter"
          aria-label="按全局角色筛选"
          @change="onRoleFilterChange"
        >
          <option value="">全部角色</option>
          <option v-for="role in ROLE_ORDER" :key="role" :value="role">
            {{ roleLabel(role) }}
          </option>
        </select>
        <label class="search-shell">
          <AppIcon name="search" :size="15" />
          <input
            v-model="keyword"
            type="search"
            placeholder="搜索姓名或邮箱…"
            @keydown.enter.prevent="applySearch"
          />
        </label>
        <button type="button" class="btn btn-ghost btn-sm" @click="applySearch">搜索</button>
        <button v-if="activeFilters" type="button" class="text-btn" @click="resetFilters">
          清除筛选
        </button>
        <button type="button" class="icon-btn" title="刷新" @click="refreshAll">
          <AppIcon name="refresh" :size="16" />
        </button>
        <button type="button" class="btn btn-primary btn-sm" @click="openCreate">
          <AppIcon name="plus" :size="15" />
          新建账号
        </button>
      </div>
    </div>

    <div class="card table-card">
      <div class="table-scroll">
        <table class="accounts-table">
          <thead>
            <tr>
              <th>账号</th>
              <th>登录标识</th>
              <th>全局角色</th>
              <th>知识库</th>
              <th>状态</th>
              <th>创建时间</th>
              <th class="right">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading">
              <td colspan="7">
                <div class="table-loading">
                  <span class="spinner" aria-hidden="true" />
                  正在加载账号…
                </div>
              </td>
            </tr>
            <tr v-else-if="items.length === 0">
              <td colspan="7">
                <EmptyState
                  compact
                  icon="users"
                  :title="activeFilters ? '没有匹配的账号' : '暂无账号数据'"
                  :description="
                    activeFilters
                      ? '调整筛选条件后再试。'
                      : '创建账号、分配全局角色与启用状态将在这里管理。'
                  "
                />
              </td>
            </tr>
            <template v-else>
              <tr
                v-for="item in items"
                :key="item.id"
                class="clickable-row"
                @click="openDetail(item.id)"
              >
                <td>
                  <div class="account-cell">
                    <UserAvatar :name="item.name" :avatar-key="item.avatar_key" size="md" />
                    <div>
                      <strong>
                        {{ item.name }}
                        <span v-if="item.is_self" class="mini-tag soft">当前账号</span>
                      </strong>
                      <span class="micro-text">#{{ item.id }}</span>
                    </div>
                  </div>
                </td>
                <td>
                  <div class="account-contact">
                    <span><AppIcon name="mail" :size="12" />{{ item.email }}</span>
                    <span v-if="item.phone">
                      <AppIcon name="phone" :size="12" />{{ item.phone }}
                    </span>
                  </div>
                </td>
                <td>
                  <div class="role-badges">
                    <span
                      v-for="role in sortedRoles(item.roles)"
                      :key="role"
                      :class="['role-badge', roleClass(role)]"
                    >
                      {{ roleLabel(role) }}
                    </span>
                  </div>
                </td>
                <td>
                  <span class="account-kb-summary">
                    <span><AppIcon name="layers" :size="13" />{{ item.knowledge_base_count }}</span>
                    <span class="muted-cell"> 管理 {{ item.admin_knowledge_base_count }} </span>
                  </span>
                </td>
                <td>
                  <span :class="['account-status', item.status]">
                    <span class="account-status-dot" />
                    {{ item.status === 'active' ? '已启用' : '已禁用' }}
                  </span>
                </td>
                <td class="muted-cell">{{ formatDate(item.created_at) }}</td>
                <td class="right" @click.stop>
                  <div class="inline-actions end">
                    <button type="button" class="text-btn" @click="openDetail(item.id)">
                      详情
                    </button>
                    <button type="button" class="text-btn" @click="openPasswordDialog(item)">
                      重置密码
                    </button>
                    <button
                      type="button"
                      :class="['icon-btn', 'tiny', item.status === 'active' ? 'danger-icon' : '']"
                      :title="
                        item.status === 'active'
                          ? item.is_self
                            ? '不能禁用当前登录账号'
                            : '禁用账号'
                          : '启用账号'
                      "
                      :disabled="
                        pendingStatusId === item.id || (item.status === 'active' && item.is_self)
                      "
                      @click="quickToggleStatus(item)"
                    >
                      <AppIcon :name="item.status === 'active' ? 'lock' : 'check'" :size="14" />
                    </button>
                  </div>
                </td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>
      <div v-if="total > PAGE_SIZE" class="table-foot">
        <span>共 {{ total }} 个账号</span>
        <div class="pager">
          <button
            type="button"
            class="pager-btn"
            :disabled="page <= 1"
            @click="changePage(page - 1)"
          >
            <AppIcon name="chevronRight" :size="14" class="flip-x" />
            上一页
          </button>
          <span class="pager-current">{{ page }} / {{ pageCount }}</span>
          <button
            type="button"
            class="pager-btn"
            :disabled="page >= pageCount"
            @click="changePage(page + 1)"
          >
            下一页
            <AppIcon name="chevronRight" :size="14" />
          </button>
        </div>
      </div>
    </div>

    <AppDialog
      :open="createOpen"
      title="新建账号"
      subtitle="新账号默认无知识库权限，加入知识库需在知识库成员中维护"
      @close="createOpen = false"
    >
      <div class="form-stack">
        <div class="form-grid-2">
          <label class="field">
            <span>姓名</span>
            <input v-model="createForm.name" maxlength="80" placeholder="例如：林客服" />
          </label>
          <label class="field">
            <span>登录邮箱</span>
            <input
              v-model="createForm.email"
              type="email"
              maxlength="255"
              placeholder="name@company.com"
            />
          </label>
        </div>
        <label class="field">
          <span>初始密码</span>
          <span class="password-input">
            <input
              v-model="createForm.password"
              :type="showCreatePassword ? 'text' : 'password'"
              minlength="8"
              maxlength="128"
              autocomplete="new-password"
              placeholder="至少 8 位，创建后请安全告知"
            />
            <button
              type="button"
              class="icon-btn sm"
              :title="showCreatePassword ? '隐藏密码' : '显示密码'"
              @click="showCreatePassword = !showCreatePassword"
            >
              <AppIcon :name="showCreatePassword ? 'eyeOff' : 'eye'" :size="15" />
            </button>
          </span>
        </label>
        <div class="field">
          <span>全局角色</span>
          <div class="role-option-grid">
            <label
              v-for="role in ROLE_ORDER"
              :key="role"
              :class="['role-option', { checked: createForm.roleCodes.includes(role) }]"
            >
              <input
                type="checkbox"
                :checked="createForm.roleCodes.includes(role)"
                @change="toggleFormRole(role)"
              />
              <span>
                <strong>{{ roleLabel(role) }}</strong>
                <small>{{ role }}</small>
              </span>
            </label>
          </div>
        </div>
        <p v-if="createError" class="field-error">{{ createError }}</p>
        <p class="micro-text">
          创建账号会写入审计日志；系统不提供自助注册，也不会返回初始密码明文。
        </p>
      </div>
      <template #footer>
        <button type="button" class="btn btn-ghost" @click="createOpen = false">取消</button>
        <button
          type="button"
          class="btn btn-primary"
          :disabled="createPending"
          @click="submitCreate"
        >
          {{ createPending ? '创建中…' : '创建账号' }}
        </button>
      </template>
    </AppDialog>

    <AppDrawer
      :open="detailOpen"
      :title="detail?.name ?? '账号详情'"
      :subtitle="detail ? `${detail.email} · #${detail.id}` : '正在加载…'"
      wide
      @close="closeDetail"
    >
      <div v-if="detailLoading && !detail" class="table-loading">
        <span class="spinner" aria-hidden="true" />
        正在加载账号详情…
      </div>
      <div v-else-if="detail" class="page-stack">
        <div class="account-detail-hero">
          <UserAvatar :name="detail.name" :avatar-key="detail.avatar_key" size="lg" />
          <div>
            <strong>
              {{ detail.name }}
              <span v-if="detail.is_self" class="mini-tag soft">当前账号</span>
            </strong>
            <p>
              {{ detail.email }}<span v-if="detail.phone"> · {{ detail.phone }}</span>
            </p>
            <div class="role-badges">
              <span
                v-for="role in sortedRoles(detail.roles)"
                :key="role"
                :class="['role-badge', roleClass(role)]"
              >
                {{ roleLabel(role) }}
              </span>
            </div>
          </div>
          <span :class="['account-status', detail.status]">
            <span class="account-status-dot" />
            {{ detail.status === 'active' ? '已启用' : '已禁用' }}
          </span>
        </div>

        <div class="detail-meta-grid">
          <div>
            <span>创建时间</span><strong>{{ formatTime(detail.created_at) }}</strong>
          </div>
          <div>
            <span>最近更新</span><strong>{{ formatTime(detail.updated_at) }}</strong>
          </div>
          <div>
            <span>禁用时间</span><strong>{{ formatTime(detail.disabled_at) }}</strong>
          </div>
          <div>
            <span>知识库 / 管理</span>
            <strong>
              {{ detail.knowledge_base_count }} / {{ detail.admin_knowledge_base_count }}
            </strong>
          </div>
        </div>

        <section class="detail-block">
          <div class="section-head">
            <div>
              <p class="eyebrow">Roles</p>
              <h3>全局角色</h3>
            </div>
            <button
              type="button"
              class="btn btn-primary btn-sm"
              :disabled="rolesPending || !rolesDirty || roleDraft.length === 0"
              @click="saveRoles"
            >
              {{ rolesPending ? '保存中…' : '保存角色' }}
            </button>
          </div>
          <div class="role-option-grid">
            <label
              v-for="role in ROLE_ORDER"
              :key="role"
              :class="['role-option', { checked: roleDraft.includes(role) }]"
            >
              <input
                type="checkbox"
                :checked="roleDraft.includes(role)"
                @change="toggleDraftRole(role)"
              />
              <span>
                <strong>{{ roleLabel(role) }}</strong>
                <small>{{ role }}</small>
              </span>
            </label>
          </div>
          <p class="micro-text">
            角色立即生效；知识库管理权限仍需「kb_admin 角色 + 成员管理员标记」同时满足。
          </p>
        </section>

        <section class="detail-block">
          <div class="section-head">
            <div>
              <p class="eyebrow">Memberships</p>
              <h3>知识库成员关系</h3>
            </div>
            <span class="badge badge-soft">{{ detail.knowledge_base_memberships.length }} 个</span>
          </div>
          <div v-if="detail.knowledge_base_memberships.length" class="account-kb-list">
            <div
              v-for="membership in detail.knowledge_base_memberships"
              :key="membership.knowledge_base_id"
              class="account-kb-row"
            >
              <span class="kb-color-block small">
                <AppIcon name="layers" :size="13" />
              </span>
              <div>
                <strong>{{ membership.knowledge_base_name }}</strong>
                <span class="micro-text"> 加入于 {{ formatDate(membership.joined_at) }} </span>
              </div>
              <span v-if="membership.is_admin" class="mini-tag">知识库管理员</span>
              <span v-else class="mini-tag soft">成员</span>
            </div>
          </div>
          <p v-else class="micro-text">
            该账号尚未加入任何 active 知识库。加入知识库由知识库管理员在「知识库管理」中完成。
          </p>
        </section>

        <div class="drawer-danger-zone account-danger-zone">
          <div>
            <strong>账号安全</strong>
            <span>重置密码会使该账号已有会话立即失效；禁用账号会阻止其继续登录。</span>
          </div>
          <div class="inline-actions">
            <button
              type="button"
              class="btn btn-secondary btn-sm"
              @click="openPasswordDialog(detail)"
            >
              <AppIcon name="lock" :size="14" />
              重置密码
            </button>
            <button
              v-if="detail.status === 'active'"
              type="button"
              class="btn btn-danger btn-sm"
              :disabled="detail.is_self"
              :title="detail.is_self ? '不能禁用当前登录账号' : '禁用账号'"
              @click="openStatusDialog(detail, 'disabled')"
            >
              <AppIcon name="lock" :size="14" />
              禁用账号
            </button>
            <button
              v-else
              type="button"
              class="btn btn-secondary btn-sm"
              @click="openStatusDialog(detail, 'active')"
            >
              <AppIcon name="check" :size="14" />
              启用账号
            </button>
          </div>
        </div>
      </div>
      <template #footer>
        <button type="button" class="btn btn-ghost" @click="closeDetail">关闭</button>
      </template>
    </AppDrawer>

    <AppDialog
      :open="passwordOpen"
      title="重置账号密码"
      :subtitle="passwordTarget ? `${passwordTarget.name} · ${passwordTarget.email}` : ''"
      @close="passwordOpen = false"
    >
      <div class="form-stack">
        <div class="notice-banner warning">
          <AppIcon name="alert" :size="16" />
          <div>
            <strong>重置后立即退出</strong>
            <span>
              该账号的全部已有会话与记住登录令牌都会失效，需要重新登录。
              <template v-if="passwordTargetIsSelf">你将立即退出当前会话。</template>
            </span>
          </div>
        </div>
        <label class="field">
          <span>新密码</span>
          <span class="password-input">
            <input
              v-model="passwordForm.newPassword"
              :type="showPassword ? 'text' : 'password'"
              minlength="8"
              maxlength="128"
              autocomplete="new-password"
              placeholder="至少 8 位"
            />
            <button
              type="button"
              class="icon-btn sm"
              :title="showPassword ? '隐藏密码' : '显示密码'"
              @click="showPassword = !showPassword"
            >
              <AppIcon :name="showPassword ? 'eyeOff' : 'eye'" :size="15" />
            </button>
          </span>
        </label>
        <label class="field">
          <span>确认新密码</span>
          <input
            v-model="passwordForm.confirmPassword"
            :type="showPassword ? 'text' : 'password'"
            minlength="8"
            maxlength="128"
            autocomplete="new-password"
            placeholder="再次输入新密码"
          />
        </label>
        <p v-if="passwordError" class="field-error">{{ passwordError }}</p>
        <p class="micro-text">管理员无法查看密码明文；请通过安全渠道将新密码告知账号持有人。</p>
      </div>
      <template #footer>
        <button type="button" class="btn btn-ghost" @click="passwordOpen = false">取消</button>
        <button
          type="button"
          class="btn btn-primary"
          :disabled="passwordPending"
          @click="submitPasswordReset"
        >
          {{ passwordPending ? '重置中…' : '确认重置' }}
        </button>
      </template>
    </AppDialog>

    <AppDialog
      :open="statusOpen"
      :title="statusNext === 'disabled' ? '禁用账号' : '启用账号'"
      :subtitle="statusTarget ? `${statusTarget.name} · ${statusTarget.email}` : ''"
      @close="statusOpen = false"
    >
      <div v-if="statusTarget" class="form-stack">
        <div :class="['notice-banner', statusNext === 'disabled' ? 'danger' : 'success']">
          <AppIcon :name="statusNext === 'disabled' ? 'alert' : 'check'" :size="16" />
          <div>
            <strong>
              {{
                statusNext === 'disabled'
                  ? '禁用后该账号立即失去访问能力'
                  : '启用后该账号可重新登录'
              }}
            </strong>
            <span v-if="statusNext === 'disabled'">
              历史、工单、反馈、文档与成员关系都会保留；旧令牌不会恢复，需重新登录。
            </span>
            <span v-else> 不恢复禁用前的会话，用户需要重新输入密码登录。 </span>
          </div>
        </div>
        <p v-if="statusTargetIsSelf" class="field-error">不能禁用当前登录账号。</p>
      </div>
      <template #footer>
        <button type="button" class="btn btn-ghost" @click="statusOpen = false">取消</button>
        <button
          type="button"
          :class="['btn', statusNext === 'disabled' ? 'btn-danger' : 'btn-primary']"
          :disabled="statusPending || statusTargetIsSelf"
          @click="submitStatusChange"
        >
          {{ statusPending ? '处理中…' : statusNext === 'disabled' ? '确认禁用' : '确认启用' }}
        </button>
      </template>
    </AppDialog>
  </div>
</template>
