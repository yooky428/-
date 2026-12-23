<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { errorMessage } from '@/api'
import { knowledgeApi } from '@/api/knowledge'
import AppDialog from '@/components/ui/AppDialog.vue'
import AppDrawer from '@/components/ui/AppDrawer.vue'
import AppIcon from '@/components/ui/AppIcon.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import { useAuthStore } from '@/stores/auth'
import { useToastStore } from '@/stores/toasts'
import type { KnowledgeBase } from '@/types/knowledge'

const PAGE_SIZE = 20

const auth = useAuthStore()
const toasts = useToastStore()

const loading = ref(false)
const items = ref<KnowledgeBase[]>([])
const total = ref(0)
const page = ref(1)
const keyword = ref('')
const appliedKeyword = ref('')
const onlyMine = ref(false)
const metrics = ref({ total: 0, expiring: 0, documents: 0, members: 0 })

const detailOpen = ref(false)
const detail = ref<KnowledgeBase | null>(null)

const restoreOpen = ref(false)
const restoreTarget = ref<KnowledgeBase | null>(null)
const restorePending = ref(false)

const pageCount = computed(() => Math.max(1, Math.ceil(total.value / PAGE_SIZE)))
const currentUserId = computed(() => auth.user?.id ?? null)

function parseDate(value: string | null | undefined): Date | null {
  if (!value) return null
  return new Date(/[zZ]$|[+-]\d\d:\d\d$/.test(value) ? value : `${value}Z`)
}

function formatTime(value: string | null | undefined): string {
  const date = parseDate(value)
  if (!date) return '—'
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date)
}

function remainingTone(days: number | null): string {
  if (days === null) return 'soft'
  if (days <= 7) return 'danger'
  if (days <= 15) return 'warning'
  return 'success'
}

function remainingWidth(days: number | null): string {
  const value = Math.max(0, Math.min(30, days ?? 0))
  return `${Math.round((value / 30) * 100)}%`
}

function isMine(kb: KnowledgeBase): boolean {
  return currentUserId.value !== null && kb.deleted_by_user_id === currentUserId.value
}

function buildQuery() {
  return {
    scope: 'managed' as const,
    status: 'recycled' as const,
    q: appliedKeyword.value,
    deleted_by_me: onlyMine.value,
    page: page.value,
    page_size: PAGE_SIZE,
  }
}

async function loadList(): Promise<void> {
  loading.value = true
  try {
    const data = await knowledgeApi.knowledgeBases(buildQuery())
    items.value = data.items
    total.value = data.total
    if (page.value > pageCount.value) {
      page.value = pageCount.value
      await loadList()
    }
  } catch (error) {
    toasts.error(errorMessage(error, '回收站加载失败'))
  } finally {
    loading.value = false
  }
}

async function loadMetrics(): Promise<void> {
  try {
    const data = await knowledgeApi.knowledgeBases({
      scope: 'managed',
      status: 'recycled',
      q: appliedKeyword.value,
      deleted_by_me: onlyMine.value,
      page: 1,
      page_size: 100,
    })
    metrics.value = {
      total: data.total,
      expiring: data.items.filter(
        (item) => item.remaining_days !== null && item.remaining_days <= 7,
      ).length,
      documents: data.items.reduce((sum, item) => sum + item.document_count, 0),
      members: data.items.reduce((sum, item) => sum + item.member_count, 0),
    }
  } catch {
    metrics.value = { total: 0, expiring: 0, documents: 0, members: 0 }
  }
}

async function refreshAll(): Promise<void> {
  await Promise.all([loadList(), loadMetrics()])
}

function applySearch(): void {
  appliedKeyword.value = keyword.value.trim()
  page.value = 1
  void refreshAll()
}

function resetSearch(): void {
  keyword.value = ''
  appliedKeyword.value = ''
  page.value = 1
  void refreshAll()
}

function setOnlyMine(value: boolean): void {
  if (onlyMine.value === value) return
  onlyMine.value = value
  page.value = 1
  void refreshAll()
}

function changePage(next: number): void {
  if (next < 1 || next > pageCount.value || next === page.value) return
  page.value = next
  void loadList()
}

function openDetail(kb: KnowledgeBase): void {
  detail.value = kb
  detailOpen.value = true
}

function closeDetail(): void {
  detailOpen.value = false
  detail.value = null
}

function openRestore(kb: KnowledgeBase): void {
  restoreTarget.value = kb
  restoreOpen.value = true
}

async function submitRestore(): Promise<void> {
  if (!restoreTarget.value) return
  restorePending.value = true
  try {
    await knowledgeApi.restoreKnowledgeBase(restoreTarget.value.id)
    toasts.success(`「${restoreTarget.value.name}」已恢复`)
    restoreOpen.value = false
    restoreTarget.value = null
    closeDetail()
    await refreshAll()
  } catch (error) {
    toasts.error(errorMessage(error, '恢复失败'))
  } finally {
    restorePending.value = false
  }
}

onMounted(() => {
  void refreshAll()
})
</script>

<template>
  <div class="page-stack">
    <div class="notice-banner warning">
      <AppIcon name="alert" :size="16" />
      <div>
        <strong>回收站保留 30 天</strong>
        <span>保留期内可恢复知识库；超期后由后台任务永久删除，删除期间索引不可检索。</span>
      </div>
    </div>

    <div class="metric-grid">
      <div class="metric-card muted">
        <span class="metric-icon"><AppIcon name="trash" :size="18" /></span>
        <span class="metric-main">
          <strong>{{ metrics.total }}</strong>
          <span>{{ onlyMine ? '我删除的知识库' : '回收站知识库' }}</span>
        </span>
      </div>
      <div class="metric-card danger">
        <span class="metric-icon"><AppIcon name="clock" :size="18" /></span>
        <span class="metric-main">
          <strong>{{ metrics.expiring }}</strong>
          <span>7 天内到期</span>
        </span>
      </div>
      <div class="metric-card info">
        <span class="metric-icon"><AppIcon name="file" :size="18" /></span>
        <span class="metric-main">
          <strong>{{ metrics.documents }}</strong>
          <span>待清理文档</span>
        </span>
      </div>
      <div class="metric-card warning">
        <span class="metric-icon"><AppIcon name="users" :size="18" /></span>
        <span class="metric-main">
          <strong>{{ metrics.members }}</strong>
          <span>关联成员</span>
        </span>
      </div>
    </div>

    <div class="card toolbar">
      <div class="segmented" role="tablist" aria-label="删除人筛选">
        <button
          type="button"
          :class="{ active: !onlyMine }"
          role="tab"
          :aria-selected="!onlyMine"
          @click="setOnlyMine(false)"
        >
          全部
        </button>
        <button
          type="button"
          :class="{ active: onlyMine }"
          role="tab"
          :aria-selected="onlyMine"
          @click="setOnlyMine(true)"
        >
          我删除的
        </button>
      </div>
      <div class="toolbar-right">
        <label class="search-shell">
          <AppIcon name="search" :size="15" />
          <input
            v-model="keyword"
            type="search"
            placeholder="搜索已删除知识库…"
            @keyup.enter="applySearch"
          />
        </label>
        <button type="button" class="btn btn-ghost btn-sm" @click="applySearch">搜索</button>
        <button v-if="appliedKeyword" type="button" class="text-btn" @click="resetSearch">
          清除
        </button>
        <button type="button" class="icon-btn" title="刷新" @click="refreshAll">
          <AppIcon name="refresh" :size="16" />
        </button>
      </div>
    </div>

    <div class="card table-card">
      <div class="table-scroll">
        <table>
          <thead>
            <tr>
              <th>知识库</th>
              <th>规模</th>
              <th>删除人</th>
              <th>删除时间</th>
              <th>剩余保留</th>
              <th class="right">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading">
              <td colspan="6">
                <div class="table-loading">
                  <span class="spinner" aria-hidden="true" />
                  正在加载回收站…
                </div>
              </td>
            </tr>
            <tr v-else-if="items.length === 0">
              <td colspan="6">
                <EmptyState
                  compact
                  icon="trash"
                  :title="appliedKeyword || onlyMine ? '没有匹配的已删除知识库' : '回收站为空'"
                  :description="
                    appliedKeyword || onlyMine
                      ? '调整筛选条件后再试。'
                      : '删除的知识库会在这里保留 30 天，期间可随时恢复。'
                  "
                />
              </td>
            </tr>
            <template v-else>
              <tr v-for="kb in items" :key="kb.id" class="clickable-row" @click="openDetail(kb)">
                <td>
                  <div class="recycle-kb-cell">
                    <span class="kb-dot" :style="{ background: kb.color }" />
                    <div>
                      <strong>{{ kb.name }}</strong>
                      <span class="micro-text">
                        {{ kb.description || '暂无描述' }}
                      </span>
                    </div>
                  </div>
                </td>
                <td>
                  <span class="recycle-scale">
                    <AppIcon name="file" :size="13" />{{ kb.document_count }}
                    <span class="muted-cell">文档</span>
                    <AppIcon name="users" :size="13" />{{ kb.member_count }}
                    <span class="muted-cell">成员</span>
                  </span>
                </td>
                <td>
                  <span class="person-cell">
                    <span class="mini-avatar">{{ (kb.deleted_by_name || '?').slice(0, 1) }}</span>
                    {{ kb.deleted_by_name || '已注销用户' }}
                  </span>
                </td>
                <td>{{ formatTime(kb.deleted_at) }}</td>
                <td>
                  <div class="retention-cell">
                    <span :class="['badge', `badge-${remainingTone(kb.remaining_days)}`]">
                      {{ kb.remaining_days ?? 0 }} 天
                    </span>
                    <span class="retention-bar">
                      <span
                        :class="['retention-fill', remainingTone(kb.remaining_days)]"
                        :style="{ width: remainingWidth(kb.remaining_days) }"
                      />
                    </span>
                  </div>
                </td>
                <td class="right">
                  <div class="inline-actions end" @click.stop>
                    <button type="button" class="text-btn" @click="openDetail(kb)">详情</button>
                    <button type="button" class="btn btn-secondary btn-sm" @click="openRestore(kb)">
                      <AppIcon name="refresh" :size="14" />
                      恢复
                    </button>
                  </div>
                </td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>
      <div v-if="total > PAGE_SIZE" class="table-foot">
        <span>共 {{ total }} 个已删除知识库</span>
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

    <AppDrawer
      :open="detailOpen"
      :title="detail?.name ?? '已删除知识库'"
      subtitle="回收站 · 30 天内可恢复"
      @close="closeDetail"
    >
      <div v-if="detail" class="page-stack">
        <div class="recycle-detail-hero">
          <span class="kb-color-block large" :style="{ background: detail.color }">
            <AppIcon name="trash" :size="22" />
          </span>
          <div>
            <strong>{{ detail.name }}</strong>
            <p>{{ detail.description || '暂无描述。' }}</p>
          </div>
          <span :class="['badge', `badge-${remainingTone(detail.remaining_days)}`]">
            剩余 {{ detail.remaining_days ?? 0 }} 天
          </span>
        </div>

        <div class="retention-panel">
          <div class="retention-panel-head">
            <span>保留进度</span>
            <span>{{ formatTime(detail.purge_at) }} 到期</span>
          </div>
          <span class="retention-bar large">
            <span
              :class="['retention-fill', remainingTone(detail.remaining_days)]"
              :style="{ width: remainingWidth(detail.remaining_days) }"
            />
          </span>
          <p class="micro-text">
            到期后知识库、成员关系与文档将永久删除，且不可恢复。引用的历史回答快照仍会保留。
          </p>
        </div>

        <div class="detail-meta-grid">
          <div>
            <span>删除人</span><strong>{{ detail.deleted_by_name || '已注销用户' }}</strong>
          </div>
          <div>
            <span>删除时间</span><strong>{{ formatTime(detail.deleted_at) }}</strong>
          </div>
          <div>
            <span>原创建人</span><strong>{{ detail.created_by_name }}</strong>
          </div>
          <div>
            <span>文档 / 成员</span
            ><strong>{{ detail.document_count }} / {{ detail.member_count }}</strong>
          </div>
        </div>

        <div v-if="isMine(detail)" class="inline-actions">
          <span class="mini-tag">由我删除</span>
        </div>
      </div>
      <template #footer>
        <button type="button" class="btn btn-ghost" @click="closeDetail">关闭</button>
        <button v-if="detail" type="button" class="btn btn-primary" @click="openRestore(detail)">
          <AppIcon name="refresh" :size="15" />
          恢复知识库
        </button>
      </template>
    </AppDrawer>

    <AppDialog
      :open="restoreOpen"
      title="恢复知识库"
      subtitle="恢复后立即重新加入检索范围"
      @close="restoreOpen = false"
    >
      <div v-if="restoreTarget" class="form-stack">
        <div class="notice-banner success">
          <AppIcon name="check" :size="16" />
          <div>
            <strong>「{{ restoreTarget.name }}」</strong>
            <span>
              将恢复 {{ restoreTarget.document_count }} 篇文档与
              {{ restoreTarget.member_count }} 位成员关系，索引版本自动刷新。
            </span>
          </div>
        </div>
        <p class="micro-text">恢复后知识库回到「我管理的知识库」，已删除期间的文档不会被修改。</p>
      </div>
      <template #footer>
        <button type="button" class="btn btn-ghost" @click="restoreOpen = false">取消</button>
        <button
          type="button"
          class="btn btn-primary"
          :disabled="restorePending"
          @click="submitRestore"
        >
          {{ restorePending ? '恢复中…' : '确认恢复' }}
        </button>
      </template>
    </AppDialog>
  </div>
</template>
