/* =========================================================
   知航 · 企业知识工单助手 — 交互原型
   纯前端：所有状态保存在内存中，不依赖服务端
   ========================================================= */

/* ------------------------------
   1. 基础工具
   ------------------------------ */

const app = document.getElementById('app');
const toastRoot = document.getElementById('toast-root');

let uidCounter = 0;
let toastCounter = 0;
let streamTimer = null;
let lastDialogKey = '';
let streamTarget = null;

function uid(prefix = 'id') {
  return `${prefix}-${Date.now().toString(36)}-${++uidCounter}`;
}

function clone(value) {
  return JSON.parse(JSON.stringify(value));
}

function esc(value = '') {
  return String(value).replace(/[&<>"']/g, (c) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  }[c]));
}

function richText(text = '') {
  const escaped = esc(text)
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/`([^`]+)`/g, '<code>$1</code>');
  const lines = escaped.split(/\n+/).map((line) => line.trim()).filter(Boolean);
  const blocks = [];
  let list = null;

  const flush = () => {
    if (!list) return;
    const tag = list.type;
    blocks.push(`<${tag}>${list.items.map((item) => `<li>${item}</li>`).join('')}</${tag}>`);
    list = null;
  };

  lines.forEach((line) => {
    const ordered = line.match(/^\d+[.、]\s*(.+)$/);
    const unordered = line.match(/^[-•]\s*(.+)$/);
    if (ordered) {
      if (!list || list.type !== 'ol') {
        flush();
        list = { type: 'ol', items: [] };
      }
      list.items.push(ordered[1]);
    } else if (unordered) {
      if (!list || list.type !== 'ul') {
        flush();
        list = { type: 'ul', items: [] };
      }
      list.items.push(unordered[1]);
    } else {
      flush();
      blocks.push(`<p>${line}</p>`);
    }
  });

  flush();
  return blocks.join('');
}

function shorten(text, max = 28) {
  const value = String(text || '');
  return value.length > max ? `${value.slice(0, max)}…` : value;
}

function normalize(value = '') {
  return String(value).toLowerCase().replace(/[^\w一-龥]+/g, '');
}

function pad(n) {
  return String(n).padStart(2, '0');
}

function nowTime() {
  const d = new Date();
  return `${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function nowStr() {
  const d = new Date();
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${nowTime()}`;
}

function formatSize(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function mockHash(text) {
  let h = 0;
  for (let i = 0; i < text.length; i += 1) {
    h = (h * 31 + text.charCodeAt(i)) >>> 0;
  }
  return h.toString(16).padStart(8, '0');
}

function nextVersion(version = 'v1.0') {
  const match = String(version).match(/^(.*?)(\d+)$/);
  if (!match) return `${version}-new`;
  return `${match[1]}${Number(match[2]) + 1}`;
}

/* ------------------------------
   2. 图标
   ------------------------------ */

const ICONS = {
  home: '<path d="m3 11 9-8 9 8"/><path d="M5 10v10h14V10"/><path d="M9 20v-6h6v6"/>',
  chat: '<path d="M21 12a8 8 0 0 1-8 8H6l-3 2 1-4.5A8 8 0 1 1 21 12Z"/><path d="M8 11h8M8 14h5"/>',
  ticket: '<path d="M4 7a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v3a2 2 0 0 0 0 4v3a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-3a2 2 0 0 0 0-4V7Z"/><path d="M13 5v14"/>',
  file: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z"/><path d="M14 2v6h6M8 13h8M8 17h6"/>',
  layers: '<path d="m12 2 9 5-9 5-9-5 9-5Z"/><path d="m3 12 9 5 9-5M3 17l9 5 9-5"/>',
  spark: '<path d="M12 3v3M12 18v3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M3 12h3M18 12h3M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1"/><circle cx="12" cy="12" r="3.5"/>',
  bell: '<path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9"/><path d="M10 21h4"/>',
  chevronDown: '<path d="m6 9 6 6 6-6"/>',
  chevronRight: '<path d="m9 18 6-6-6-6"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
  upload: '<path d="M12 16V4M7 9l5-5 5 5"/><path d="M4 20h16"/>',
  send: '<path d="m22 2-7 20-4-9-9-4 20-7Z"/><path d="M22 2 11 13"/>',
  thumbUp: '<path d="M7 10v11H4V10h3Z"/><path d="M7 10 11 3a2 2 0 0 1 2 2v4h5a2 2 0 0 1 2 2.3l-1.2 7A2 2 0 0 1 16.8 21H7"/>',
  thumbDown: '<path d="M17 14V3h3v11h-3Z"/><path d="M17 14 13 21a2 2 0 0 1-2-2v-4H6a2 2 0 0 1-2-2.3l1.2-7A2 2 0 0 1 7.2 3H17"/>',
  close: '<path d="M18 6 6 18M6 6l12 12"/>',
  check: '<path d="m5 12 4 4L19 6"/>',
  alert: '<path d="M12 9v4M12 17h.01"/><path d="M10.3 3.9 2.4 18a2 2 0 0 0 1.7 3h15.8a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
  logout: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><path d="m16 17 5-5-5-5M21 12H9"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  pin: '<path d="M12 17v5"/><path d="m6 17 3.5-3.5V7L7 5V4h10v1l-2.5 2v6.5L18 17H6Z"/>',
  edit: '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/>',
  refresh: '<path d="M20 11a8 8 0 1 0-2.3 5.7"/><path d="M20 4v7h-7"/>',
  trash: '<path d="M3 6h18M8 6V4h8v2M6 6l1 15h10l1-15"/><path d="M10 11v6M14 11v6"/>',
  replace: '<path d="M4 7h11a4 4 0 0 1 4 4v1"/><path d="m16 4 3 3-3 3"/><path d="M20 17H9a4 4 0 0 1-4-4v-1"/><path d="m8 20-3-3 3-3"/>',
  eye: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/>',
  book: '<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2Z"/>',
  database: '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
  shield: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10Z"/><path d="m9 12 2 2 4-4"/>',
  arrowUpRight: '<path d="M7 17 17 7M7 7h10v10"/>',
  arrowLeft: '<path d="M19 12H5M12 19l-7-7 7-7"/>',
  copy: '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h10"/>',
  stop: '<rect x="6" y="6" width="12" height="12" rx="2"/>',
  paperclip: '<path d="m21.4 11.6-8.9 8.9a5 5 0 0 1-7.1-7.1l9.2-9.2a3.4 3.4 0 0 1 4.8 4.8l-9.2 9.2a1.8 1.8 0 0 1-2.5-2.5l8.5-8.5"/>',
  menu: '<path d="M4 7h16M4 12h16M4 17h16"/>',
  help: '<circle cx="12" cy="12" r="9"/><path d="M9.5 9a2.5 2.5 0 1 1 4.4 1.6c-.8.8-1.4 1.2-1.4 2.4M12 17h.01"/>',
  lock: '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
  inbox: '<path d="M4 4h16v16H4z"/><path d="M4 13h5l2 3h2l2-3h5"/>',
  reset: '<path d="M3 12a9 9 0 1 0 3-6.7"/><path d="M3 4v5h5"/>',
  settings: '<path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3"/><path d="M1 14h6M9 8h6M17 16h6"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  moon: '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8Z"/>',
  monitor: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
  download: '<path d="M12 3v12M7 10l5 5 5-5"/><path d="M5 21h14"/>',
};

function icon(name, size = 18) {
  const body = ICONS[name] || '';
  return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
}

/* ------------------------------
   3. 应用状态
   ------------------------------ */

const HISTORY_STORAGE_KEY = 'zhihang-history-v1';

function loadHistory() {
  try {
    const raw = localStorage.getItem(HISTORY_STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw);
      if (Array.isArray(parsed)) return parsed;
    }
  } catch (error) {
    // localStorage 不可用时回退到种子数据
  }
  return clone(SEED_HISTORY);
}

function saveHistory() {
  try {
    localStorage.setItem(HISTORY_STORAGE_KEY, JSON.stringify(state.history));
  } catch (error) {
    // 忽略无法写入 localStorage 的情况
  }
}

const PREFS_STORAGE_KEY = 'zhihang-preferences-v1';
const DEFAULT_PREFS = {
  theme: 'light',
  background: 'cloud',
  accent: 'indigo',
  reduceMotion: false,
  defaultView: 'home',
};
const BG_OPTIONS = [
  { id: 'cloud', label: '云白', color: '#f5f6fa', dark: '#0b1020' },
  { id: 'mist', label: '雾灰', color: '#eceff4', dark: '#0f1218' },
  { id: 'sky', label: '浅蓝', color: '#edf3ff', dark: '#0a1730' },
  { id: 'warm', label: '暖米', color: '#f7f2ea', dark: '#1a1410' },
];
const ACCENT_OPTIONS = [
  { id: 'indigo', label: '靛蓝', color: '#4f46e5' },
  { id: 'blue', label: '科技蓝', color: '#2563eb' },
  { id: 'teal', label: '青绿', color: '#0f766e' },
  { id: 'violet', label: '紫罗兰', color: '#7c3aed' },
];

function loadPrefs() {
  const fallback = { ...DEFAULT_PREFS };
  try {
    const raw = localStorage.getItem(PREFS_STORAGE_KEY);
    if (!raw) return fallback;
    const parsed = JSON.parse(raw);
    const prefs = { ...fallback, ...(parsed && typeof parsed === 'object' ? parsed : {}) };
    if (!['light', 'dark', 'system'].includes(prefs.theme)) prefs.theme = fallback.theme;
    if (!BG_OPTIONS.some((item) => item.id === prefs.background)) prefs.background = fallback.background;
    if (!ACCENT_OPTIONS.some((item) => item.id === prefs.accent)) prefs.accent = fallback.accent;
    if (!['home', 'qa'].includes(prefs.defaultView)) prefs.defaultView = fallback.defaultView;
    prefs.reduceMotion = !!prefs.reduceMotion;
    return prefs;
  } catch (error) {
    return fallback;
  }
}

function savePrefs() {
  try {
    localStorage.setItem(PREFS_STORAGE_KEY, JSON.stringify(state.prefs));
  } catch (error) {
    // 忽略无法写入 localStorage 的情况
  }
}

function exportHistory() {
  if (!state.user) return;
  const rows = state.history.filter((h) => h.userId === state.user.id);
  if (!rows.length) {
    showToast('还没有可导出的历史记录', 'info');
    return;
  }
  const payload = {
    exportedAt: new Date().toISOString(),
    user: { id: state.user.id, name: state.user.name, role: state.user.roleLabel },
    count: rows.length,
    history: rows,
  };
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  const date = new Date().toISOString().slice(0, 10);
  link.href = url;
  link.download = `zhihang-history-${date}.json`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  showToast(`已导出 ${rows.length} 条问答历史`);
}

function systemPrefersDark() {
  return typeof window !== 'undefined'
    && typeof window.matchMedia === 'function'
    && window.matchMedia('(prefers-color-scheme: dark)').matches;
}

function resolvedTheme() {
  const prefs = state.prefs || DEFAULT_PREFS;
  if (prefs.theme === 'system') return systemPrefersDark() ? 'dark' : 'light';
  return prefs.theme === 'dark' ? 'dark' : 'light';
}

function applyPreferences() {
  if (typeof document === 'undefined') return;
  const prefs = state.prefs || DEFAULT_PREFS;
  const theme = resolvedTheme();
  const root = document.documentElement;
  if (root) root.style.colorScheme = theme;
  document.body.dataset.theme = theme;
  document.body.dataset.themePref = prefs.theme;
  document.body.dataset.bg = prefs.background;
  document.body.dataset.accent = prefs.accent;
  document.body.classList.toggle('reduce-motion', !!prefs.reduceMotion);
}

const THREADS_STORAGE_KEY = 'zhihang-threads-v1';

function normalizeStoredMessage(message) {
  if (!message || typeof message !== 'object' || !message.role) return null;
  return {
    ...message,
    streaming: false,
    stopped: !!(message.stopped || (message.streaming && message.streamedText)),
  };
}

function normalizeStoredThread(thread) {
  if (!thread || typeof thread !== 'object' || typeof thread.id !== 'string') return null;
  return {
    id: thread.id,
    title: typeof thread.title === 'string' && thread.title.trim() ? thread.title : '新会话',
    messages: Array.isArray(thread.messages) ? thread.messages.map(normalizeStoredMessage).filter(Boolean) : [],
    lastExchange: thread.lastExchange && typeof thread.lastExchange === 'object' ? thread.lastExchange : null,
    pendingClarification: thread.pendingClarification && typeof thread.pendingClarification === 'object' ? thread.pendingClarification : null,
    pinned: !!thread.pinned,
    createdAt: thread.createdAt || nowStr(),
    updatedAt: thread.updatedAt || nowStr(),
  };
}

function loadThreadState() {
  const empty = { threadsByUser: {}, currentThreadIds: {} };
  try {
    const raw = localStorage.getItem(THREADS_STORAGE_KEY);
    if (!raw) return empty;
    const parsed = JSON.parse(raw);
    const threadsByUser = {};
    const currentThreadIds = {};
    Object.entries(parsed?.threadsByUser || {}).forEach(([userId, threads]) => {
      if (!Array.isArray(threads)) return;
      const clean = threads.map(normalizeStoredThread).filter(Boolean);
      if (clean.length) threadsByUser[userId] = clean;
    });
    Object.entries(parsed?.currentThreadIds || {}).forEach(([userId, threadId]) => {
      if ((threadsByUser[userId] || []).some((thread) => thread.id === threadId)) {
        currentThreadIds[userId] = threadId;
      }
    });
    return { threadsByUser, currentThreadIds };
  } catch (error) {
    return empty;
  }
}

function saveThreadState() {
  try {
    localStorage.setItem(THREADS_STORAGE_KEY, JSON.stringify({
      threadsByUser: state.threadsByUser,
      currentThreadIds: state.currentThreadIds,
    }));
  } catch (error) {
    // 忽略无法写入 localStorage 的情况
  }
}

const restoredThreadState = loadThreadState();

const state = {
  user: null,
  selectedLoginUser: 'u1',
  loginStage: 'landing',
  view: 'qa',
  sidebarOpen: false,
  userMenuOpen: false,
  notificationsOpen: false,
  users: clone(DEMO_USERS),
  nextUserId: 7,
  kbs: clone(SEED_KBS),
  docs: clone(SEED_DOCS),
  tickets: clone(SEED_TICKETS),
  feedbacks: clone(SEED_FEEDBACKS),
  history: loadHistory(),
  prefs: loadPrefs(),
  historyFilter: { q: '', from: '', to: '', scope: 'mine', userId: 'all' },
  qa: {
    messages: [],
    processing: false,
    streaming: false,
    pendingClarification: null,
    lastExchange: null,
  },
  uploadQueue: [],
  threadsByUser: restoredThreadState.threadsByUser,
  currentThreadIds: restoredThreadState.currentThreadIds,
  currentThreadId: null,
  threadMenuOpen: false,
  qaDraft: '',
  paletteIndex: -1,
  ticketMode: 'reply',
  ticketDraft: '',
  docsFilter: { kb: 'all', status: 'all', q: '' },
  kbTab: 'active',
  recycleBin: [],
  accountFilter: { q: '' },
  ticketFilter: { status: 'all', source: 'all', creator: 'all', q: '', sort: 'updated', kb: 'all' },
  feedbackFilter: { type: 'all', q: '', from: '', to: '', answerType: 'all', reason: 'all' },
  drawer: null,
  modal: null,
  toasts: [],
  nextTicketId: 1045,
  nextFeedbackId: 1006,
  answerCache: new Map(),
  scrollChat: false,
  scrollTop: false,
  restoreContentFocus: false,
};

/* ------------------------------
   4. 派生数据与权限
   ------------------------------ */

function getUserById(id) {
  return state.users.find((u) => u.id === id) || null;
}

function userKbSummary(user) {
  if (!user) return '0 个知识库';
  if (user.roles.includes('global_admin')) return `${state.kbs.length} 个知识库（全部）`;
  return `${state.kbs.filter((kb) => kb.members.includes(user.id)).length} 个知识库`;
}

function roleLabelForRoles(roles) {
  const labels = [];
  if (roles.includes('global_admin')) labels.push('全局管理员');
  if (roles.includes('admin')) labels.push('知识库管理员');
  if (roles.includes('agent')) labels.push('客服人员');
  if (!labels.length) labels.push('普通用户');
  return labels.join(' · ');
}

function getKbById(id) {
  return state.kbs.find((kb) => kb.id === id) || null;
}

function kbColor(id) {
  return getKbById(id)?.color || '#98a2b3';
}

function hasRole(role) {
  return !!state.user && state.user.roles.includes(role);
}

function isGlobalAdmin() {
  return hasRole('global_admin');
}

function isAdmin() {
  return hasRole('admin') || isGlobalAdmin();
}

function isAgent() {
  return hasRole('agent');
}

function canViewAllTickets() {
  return isAdmin() || isAgent();
}

function canReplyTicket() {
  return isAgent();
}

function canViewFeedback() {
  return isAdmin() || isAgent();
}

function accessibleKbs() {
  if (!state.user) return [];
  if (isGlobalAdmin()) return state.kbs;
  return state.kbs.filter((kb) => kb.members.includes(state.user.id));
}

function adminKbs() {
  if (!state.user || !isAdmin()) return [];
  if (isGlobalAdmin()) return state.kbs;
  return state.kbs.filter((kb) => kb.admins.includes(state.user.id));
}

function visibleDocs() {
  const ids = adminKbs().map((kb) => kb.id);
  return state.docs.filter((doc) => ids.includes(doc.kbId));
}

function accessibleDocs() {
  const ids = accessibleKbs().map((kb) => kb.id);
  return state.docs.filter((doc) => ids.includes(doc.kbId));
}

function visibleTickets() {
  if (!state.user) return [];
  const base = canViewAllTickets()
    ? state.tickets
    : state.tickets.filter((t) => t.creator === state.user.id);
  const kbFilter = canViewAllTickets() ? (state.ticketFilter?.kb || 'all') : 'all';
  const sourceFilter = canViewAllTickets() ? (state.ticketFilter?.source || 'all') : 'all';
  const creatorFilter = canViewAllTickets() ? (state.ticketFilter?.creator || 'all') : 'all';
  const filtered = base.filter((t) => (
    (kbFilter === 'all' || t.kbId === kbFilter)
    && (sourceFilter === 'all' || t.source === sourceFilter)
    && (creatorFilter === 'all' || t.creator === creatorFilter)
  ));
  const sort = state.ticketFilter?.sort || 'updated';
  return [...filtered].sort((a, b) => (
    sort === 'created'
      ? b.createdAt.localeCompare(a.createdAt)
      : (b.updatedAt || b.createdAt).localeCompare(a.updatedAt || a.createdAt)
  ));
}

function supportUserIds() {
  return state.users
    .filter((u) => u.roles.includes('agent') || u.roles.includes('admin'))
    .map((u) => u.id);
}

function unreadCount() {
  if (!state.user) return 0;
  if (canViewAllTickets()) {
    return state.tickets.filter(
      (t) => t.unreadFor.includes(state.user.id) && t.status === 'pending',
    ).length;
  }
  return state.tickets.filter(
    (t) => t.creator === state.user.id && t.unreadFor.includes(state.user.id),
  ).length;
}

function getNotifications() {
  if (!state.user) return [];
  const items = [];
  state.tickets.forEach((t) => {
    if (!t.unreadFor.includes(state.user.id)) return;

    if (canViewAllTickets()) {
      if (t.status === 'pending') {
        items.push({
          id: t.id,
          ticketId: t.id,
          title: '工单待处理',
          body: t.subject,
          time: t.updatedAt,
        });
      }
      return;
    }

    if (t.creator !== state.user.id) return;
    const last = [...t.messages]
      .reverse()
      .find((m) => m.sender !== 'system' && m.sender !== state.user.id && !m.internal);

    if (t.status === 'closed') {
      items.push({
        id: t.id,
        ticketId: t.id,
        title: '工单已关闭',
        body: t.subject,
        time: t.updatedAt,
      });
    } else {
      items.push({
        id: t.id,
        ticketId: t.id,
        title: '客服回复了你的工单',
        body: last?.text || t.subject,
        time: t.updatedAt,
      });
    }
  });
  return items.sort((a, b) => b.time.localeCompare(a.time));
}

function notificationCount() {
  return getNotifications().length;
}

function renderNotificationPanel() {
  const items = getNotifications();
  return `<div class="notification-panel">
    <div class="notification-head"><strong>通知</strong><button class="link-btn" data-action="mark-notifications-read" ${items.length ? '' : 'disabled'}>全部已读</button></div>
    <div class="notification-list">
      ${items.length
        ? items.map((n) => `<button class="notification-item" data-action="open-notification" data-id="${n.ticketId}">
            <span class="notification-dot"></span>
            <span class="notification-main"><strong>${esc(n.title)}</strong><span>${esc(n.body)}</span><small>${esc(n.time)}</small></span>
          </button>`).join('')
        : '<div class="notification-empty">暂无新通知</div>'}
    </div>
    <button class="notification-foot" data-action="notifications-all-tickets">查看全部工单 ${icon('arrowUpRight', 14)}</button>
  </div>`;
}

function getSuggestions() {
  if (!state.user) return [];
  const kbIds = accessibleKbs().map((kb) => kb.id);
  return FAQ_CATALOG
    .filter((item) => kbIds.includes(item.kbId))
    .sort((a, b) => b.frequency - a.frequency)
    .slice(0, 4)
    .map((item) => item.q);
}

function docStatusMeta(status) {
  const map = {
    pending: { label: '等待解析', className: 'status-pending' },
    parsing: { label: '解析中', className: 'status-parsing' },
    success: { label: '已就绪', className: 'status-success' },
    failed: { label: '解析失败', className: 'status-failed' },
  };
  return map[status] || { label: status, className: 'status-pending' };
}

function ticketStatusMeta(status) {
  const map = {
    pending: { label: '待处理', className: 'ticket-pending' },
    replied: { label: '已回复', className: 'ticket-replied' },
    closed: { label: '已关闭', className: 'ticket-closed' },
    cancelled: { label: '已取消', className: 'ticket-cancelled' },
  };
  return map[status] || { label: status, className: 'ticket-closed' };
}

function isOpenTicket(ticket) {
  return ticket.status === 'pending' || ticket.status === 'replied';
}

function citationStatus(citation) {
  const doc = state.docs.find((d) => d.id === citation.docId);
  if (!doc) return { label: '已删除', className: 'mini-danger' };
  if (doc.version !== citation.version) return { label: '已更新', className: 'mini-warning' };
  return null;
}

/* ------------------------------
   5. 根渲染 / Toast
   ------------------------------ */

function render() {
  applyPreferences();
  if (!state.user) {
    app.innerHTML = state.loginStage === 'landing' ? renderLanding() : renderLogin();
    renderToasts();
    return;
  }

  normalizeView();

  const chat = document.getElementById('chat-scroll');
  const prevChat = chat ? chat.scrollTop : 0;
  const settingsBody = document.querySelector('.settings-body');
  const prevSettingsScroll = settingsBody ? settingsBody.scrollTop : 0;
  const prevWindow = window.scrollY;

  app.innerHTML = `${renderShell()}${renderModal()}${renderDrawer()}`;
  syncDialogFocus();

  if (state.drawer?.type === 'settings' && prevSettingsScroll) {
    const nextSettings = document.querySelector('.settings-body');
    if (nextSettings) nextSettings.scrollTop = prevSettingsScroll;
  }

  if (state.scrollChat) {
    scrollChat();
    state.scrollChat = false;
  } else if (chat) {
    const next = document.getElementById('chat-scroll');
    if (next) next.scrollTop = prevChat;
  }

  if (state.scrollTop) {
    window.scrollTo(0, 0);
    state.scrollTop = false;
  } else {
    window.scrollTo(0, prevWindow);
  }

  renderToasts();
}

function syncDialogFocus() {
  const dialogKey = state.modal
    ? `modal:${state.modal.type}:${state.modal.id || ''}`
    : state.drawer
      ? `drawer:${state.drawer.type}:${state.drawer.id || ''}`
      : '';
  if (dialogKey && dialogKey !== lastDialogKey) {
    const container = app.querySelector('.modal, .drawer, .search-palette');
    if (container) {
      const preferred = container.querySelector('input:not([type="hidden"]):not([disabled]), textarea:not([disabled]), select:not([disabled])');
      setTimeout(() => (preferred || container).focus({ preventScroll: true }), 0);
    }
  }
  if (!dialogKey && lastDialogKey && state.restoreContentFocus) {
    state.restoreContentFocus = false;
    setTimeout(() => app.querySelector('.content')?.focus({ preventScroll: true }), 0);
  }
  lastDialogKey = dialogKey;
}

function trapDialogFocus(event) {
  const container = app.querySelector('.modal, .drawer, .search-palette');
  if (!container) return;
  const focusables = Array.from(container.querySelectorAll(
    'a[href], button:not([disabled]), input:not([type="hidden"]):not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
  )).filter((el) => el.getClientRects().length > 0);
  if (!focusables.length) {
    event.preventDefault();
    container.focus({ preventScroll: true });
    return;
  }
  const first = focusables[0];
  const last = focusables[focusables.length - 1];
  if (!container.contains(document.activeElement) || document.activeElement === container) {
    event.preventDefault();
    (event.shiftKey ? last : first).focus();
    return;
  }
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault();
    first.focus();
  }
}

function normalizeView() {
  if (!state.user) return;
  const allowed = ['home', 'qa', 'tickets', 'history'];
  if (isAdmin()) allowed.push('docs', 'kbs');
  else if (isAgent()) allowed.push('doc-browse');
  if (canViewFeedback()) allowed.push('feedback');
  if (isGlobalAdmin()) allowed.push('accounts');
  if (!allowed.includes(state.view)) state.view = 'qa';
}

function scrollChat() {
  const el = document.getElementById('chat-scroll');
  if (el) el.scrollTop = el.scrollHeight;
}

function renderToasts() {
  toastRoot.innerHTML = state.toasts.map((t) => {
    const iconName = t.type === 'error' || t.type === 'warning'
      ? 'alert'
      : t.type === 'info'
        ? 'help'
        : 'check';
    return `<div class="toast toast-${t.type}">${icon(iconName, 18)}<span>${esc(t.message)}</span></div>`;
  }).join('');
}

function showToast(message, type = 'success') {
  const id = ++toastCounter;
  state.toasts.push({ id, message, type });
  renderToasts();
  setTimeout(() => {
    state.toasts = state.toasts.filter((t) => t.id !== id);
    renderToasts();
  }, 3800);
}

async function copyText(text, successMessage = '已复制') {
  const value = String(text || '');
  if (!value) {
    showToast('没有可复制的内容', 'info');
    return;
  }
  try {
    await navigator.clipboard.writeText(value);
    showToast(successMessage);
  } catch (error) {
    const ta = document.createElement('textarea');
    ta.value = value;
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    try {
      document.execCommand('copy');
      showToast(successMessage);
    } catch (err) {
      showToast('复制失败，请手动选择文本', 'error');
    }
    ta.remove();
  }
}

/* ------------------------------
   6. 登录
   ------------------------------ */

function renderLanding() {
  return `<div class="landing-page">
    <header class="landing-top">
      <div class="brand brand-lg">
        <span class="brand-mark">${icon('spark', 22)}</span>
        <div class="brand-text"><strong>知航</strong><span>企业知识工单助手</span></div>
      </div>
      <span class="demo-pill dark"><span class="pulse-dot"></span>DEMO · v2.0-preview</span>
    </header>
    <main class="landing-main">
      <p class="eyebrow">Knowledge-grounded support</p>
      <h1>让每一次提问<br><em>都有据可查</em></h1>
      <p class="landing-sub">从文档检索、证据判断，到低置信转工单，完整演示企业知识助手的闭环。</p>
      <div class="hero-points landing-points">
        <span>${icon('check', 14)} 原文引用</span>
        <span>${icon('shield', 14)} 权限隔离</span>
        <span>${icon('ticket', 14)} 低置信转人工</span>
      </div>
      <button type="button" class="btn btn-landing" data-action="enter-login">
        进入登录 ${icon('arrowUpRight', 20)}
      </button>
      <p class="landing-note">演示环境 · 无需真实账号 · 所有数据仅保存在浏览器本地</p>
    </main>
    <section class="landing-preview">${renderHeroPreview()}</section>
    <footer class="landing-foot">演示数据 · 公开文档 / 自编手册 / 合成工单 · 原型 v2.0-preview · 2026-12-01</footer>
  </div>`;
}

function renderHeroPreview() {
  return `<div class="preview-window">
    <div class="preview-top">
      <span class="preview-dots"><i></i><i></i><i></i></span>
      <span class="preview-title">${icon('spark', 14)} 知识助手</span>
      <span class="preview-badge">有据回答</span>
    </div>
    <div class="preview-q">测试环境部署失败，服务起不来怎么办？</div>
    <div class="preview-a">先确认 8080 端口是否被占用，再检查数据库迁移是否执行。容器反复重启时，查看 <code>logs/app.log</code> 的第一条 ERROR。</div>
    <div class="preview-cite">
      <span class="preview-cite-icon">PDF</span>
      <span class="preview-cite-main"><strong>产品部署手册</strong><span>3. 服务启动 · 第 26 页</span></span>
      <span class="preview-arrow">${icon('arrowUpRight', 15)}</span>
    </div>
    <div class="preview-foot"><span>${icon('check', 13)} 引用 2 个片段</span><span>产品使用手册</span></div>
  </div>`;
}

function renderLogin() {
  const selected = getUserById(state.selectedLoginUser) || state.users[0];
  return `<div class="login-page">
    <section class="login-hero">
      <div class="hero-top">
        <div class="brand brand-lg">
          <span class="brand-mark">${icon('spark', 22)}</span>
          <div class="brand-text"><strong>知航</strong><span>企业知识工单助手</span></div>
        </div>
        <span class="demo-pill dark"><span class="pulse-dot"></span>DEMO · v2.0-preview</span>
      </div>
      <div class="hero-copy">
        <p class="eyebrow">Knowledge-grounded support</p>
        <h1>让每一次提问<br><em>都有据可查</em></h1>
        <p class="hero-sub">从文档检索、证据判断，到低置信转工单，完整演示企业知识助手的闭环。</p>
        <div class="hero-points">
          <span>${icon('check', 14)} 原文引用</span>
          <span>${icon('shield', 14)} 权限隔离</span>
          <span>${icon('ticket', 14)} 低置信转人工</span>
        </div>
      </div>
      <div class="hero-preview">${renderHeroPreview()}</div>
      <div class="hero-foot">演示数据 · 公开文档 / 自编手册 / 合成工单</div>
    </section>
    <section class="login-panel">
      <div class="login-card">
        <button type="button" class="back-link" data-action="back-to-landing">${icon('arrowLeft', 14)} 返回介绍</button>
        <div class="login-card-head">
          <div>
            <p class="eyebrow indigo">Welcome back</p>
            <h2>登录工作台</h2>
          </div>
          <span class="beta-pill">交互原型 · v2.0-preview</span>
        </div>
        <p class="login-sub">选择一个演示身份，体验不同角色看到的权限与流程。</p>
        <div class="demo-accounts">${renderAccountCards(selected.id)}</div>
        <form class="login-form" data-form="login">
          <div class="field">
            <label for="login-email">邮箱</label>
            <input id="login-email" name="email" type="email" value="${esc(selected.email)}" autocomplete="username">
          </div>
          <div class="field">
            <label for="login-password">密码</label>
            <input id="login-password" name="password" type="password" value="demo1234" autocomplete="current-password">
          </div>
          <button class="btn btn-primary btn-block btn-lg" type="submit">进入工作台 ${icon('arrowUpRight', 17)}</button>
        </form>
        <p class="login-note">${icon('lock', 13)} 演示环境 · 无需真实账号 · 所有数据仅保存在浏览器本地</p>
      </div>
    </section>
  </div>`;
}

function renderAccountCards(selectedId) {
  return state.users.map((u) => {
    return `<button type="button" class="account-card ${u.id === selectedId ? 'selected' : ''}" data-action="select-login-user" data-user="${u.id}">
      <span class="avatar" style="background:${u.color}">${u.initials}</span>
      <span class="account-main"><strong>${esc(u.name)}</strong><span>${esc(u.roleLabel)} · ${esc(userKbSummary(u))}</span></span>
      <span class="radio-dot"></span>
    </button>`;
  }).join('');
}

/* ------------------------------
   7. 应用外壳
   ------------------------------ */

function renderShell() {
  const user = state.user;
  const navGroups = [{
    label: '工作台',
    items: [
      { id: 'home', label: '首页', icon: 'home' },
      { id: 'qa', label: '问答助手', icon: 'chat' },
      {
        id: 'tickets',
        label: canViewAllTickets() ? '工单中心' : '我的工单',
        icon: 'ticket',
        badge: unreadCount(),
      },
      { id: 'history', label: '历史记录', icon: 'clock' },
    ],
  }];

  const ops = [];
  if (isAdmin()) {
    ops.push({ id: 'docs', label: '文档管理', icon: 'file' });
    ops.push({ id: 'kbs', label: '知识库', icon: 'layers' });
  } else if (isAgent()) {
    ops.push({ id: 'doc-browse', label: '文档浏览', icon: 'book' });
  }
  if (canViewFeedback()) {
    ops.push({ id: 'feedback', label: '反馈洞察', icon: 'spark' });
  }
  if (ops.length) navGroups.push({ label: '知识运营', items: ops });
  if (isGlobalAdmin()) {
    navGroups.push({
      label: '系统管理',
      items: [{ id: 'accounts', label: '账号与角色', icon: 'user' }],
    });
  }

  const meta = viewMeta();

  return `<div class="app-shell">
    <div class="sidebar-overlay ${state.sidebarOpen ? 'show' : ''}" data-action="toggle-sidebar"></div>
    <aside class="sidebar ${state.sidebarOpen ? 'open' : ''}">
      <div class="sidebar-head">
        <div class="brand">
          <span class="brand-mark">${icon('spark', 20)}</span>
          <div class="brand-text"><strong>知航</strong><span>知识工单助手</span></div>
        </div>
        <button class="icon-btn sidebar-close" data-action="toggle-sidebar" title="关闭菜单">${icon('close', 18)}</button>
      </div>
      <div class="workspace">
        <span class="workspace-icon">${icon('layers', 18)}</span>
        <div><strong>内部支持空间</strong><span>${accessibleKbs().length} 个知识库 · ${esc(user.roleLabel)}</span></div>
        ${icon('chevronDown', 15)}
      </div>
      <nav class="nav">
        ${navGroups.map((g) => `<div class="nav-group"><p class="nav-label">${g.label}</p>${g.items.map(renderNavItem).join('')}</div>`).join('')}
      </nav>
      <div class="sidebar-foot">
        <button class="side-link" data-action="open-guide">${icon('help', 16)} 演示指南</button>
        <button class="side-link" data-action="reset-demo">${icon('reset', 16)} 重置演示数据</button>
        <p class="build-label">原型 v2.0-preview · 2026-12-01</p>
        <div class="side-user">
          <span class="avatar sm" style="background:${user.color}">${user.initials}</span>
          <div class="side-user-main"><strong>${esc(user.name)}</strong><span>${esc(user.roleLabel)}</span></div>
          <button class="icon-btn" data-action="logout" title="退出登录">${icon('logout', 16)}</button>
        </div>
      </div>
    </aside>
    <div class="main">
      <header class="topbar">
        <div class="topbar-left">
          <button class="icon-btn only-mobile" data-action="toggle-sidebar" title="打开菜单">${icon('menu', 20)}</button>
          <div class="page-title"><h1>${meta.title}</h1><p>${meta.subtitle}</p></div>
        </div>
        <div class="topbar-right">
          <button class="topbar-search" data-action="open-search" title="搜索或提问（Ctrl/⌘ + K）">
            ${icon('search', 16)}
            <span>搜索或提问</span>
            <kbd>⌘K</kbd>
          </button>
          <span class="demo-pill"><span class="pulse-dot"></span>演示模式 · v2.0-preview</span>
          <div class="notification-wrap">
            <button class="icon-btn bell-btn" data-action="toggle-notifications" title="通知">
              ${icon('bell', 19)}
              ${notificationCount() ? `<span class="bell-badge">${notificationCount()}</span>` : ''}
            </button>
            ${state.notificationsOpen ? renderNotificationPanel() : ''}
          </div>
          <div class="user-menu-wrap">
            <button class="user-chip" data-action="toggle-user-menu">
              <span class="avatar sm" style="background:${user.color}">${user.initials}</span>
              <span class="user-chip-main"><strong>${esc(user.name)}</strong><span>${esc(user.roleLabel)}</span></span>
              ${icon('chevronDown', 15)}
            </button>
            ${state.userMenuOpen ? renderUserMenu() : ''}
          </div>
        </div>
      </header>
      <main class="content" tabindex="-1">${renderView()}</main>
    </div>
  </div>`;
}

function renderNavItem(item) {
  return `<button class="nav-item ${state.view === item.id ? 'active' : ''}" data-action="nav" data-view="${item.id}">
    <span class="nav-icon">${icon(item.icon, 18)}</span>
    <span class="nav-text">${esc(item.label)}</span>
    ${item.badge ? `<span class="nav-badge">${item.badge}</span>` : ''}
  </button>`;
}

function renderUserMenu() {
  const user = state.user;
  return `<div class="user-dropdown">
    <div class="dropdown-head"><span>切换演示身份</span><span>${esc(user.name)}</span></div>
    <div class="dropdown-list">
      ${state.users.map((u) => `<button class="dropdown-user ${u.id === user.id ? 'active' : ''}" data-action="switch-user" data-user="${u.id}">
          <span class="avatar xs" style="background:${u.color}">${u.initials}</span>
          <span class="dropdown-user-main"><strong>${esc(u.name)}</strong><span>${esc(u.roleLabel)} · ${esc(userKbSummary(u))}</span></span>
          ${u.id === user.id ? `<span class="check-mark">${icon('check', 14)}</span>` : ''}
        </button>`).join('')}
    </div>
    <div class="dropdown-sep"></div>
    <button class="dropdown-link" data-action="open-settings">${icon('settings', 16)} 个性化设置</button>
    <button class="dropdown-link" data-action="open-guide">${icon('help', 16)} 演示指南</button>
    <button class="dropdown-link danger" data-action="logout">${icon('logout', 16)} 退出登录</button>
  </div>`;
}

function viewMeta() {
  if (state.view === 'accounts') {
    return { title: '账号与角色', subtitle: '创建账号、分配全局角色；知识库成员在知识库页维护' };
  }
  if (state.view === 'doc-browse') {
    return { title: '文档浏览', subtitle: '只读查看你有权访问的文档与章节' };
  }
  if (state.view === 'home') {
    return { title: '首页', subtitle: '今天的待办、最近问答和知识库状态，一屏掌握' };
  }
  if (state.view === 'tickets') {
    return {
      title: canViewAllTickets() ? '工单中心' : '我的工单',
      subtitle: canViewAllTickets()
        ? '查看、回复并关闭由 AI 或用户发起的工单'
        : '查看你创建的工单与客服回复',
    };
  }
  if (state.view === 'history') {
    return { title: '历史记录', subtitle: '按时间和问题内容回看你的问答记录' };
  }
  if (state.view === 'docs') {
    return { title: '文档管理', subtitle: '上传、解析、索引；文档更新后历史引用保留快照' };
  }
  if (state.view === 'kbs') {
    return { title: '知识库', subtitle: '知识库是权限的最小单位，成员关系决定检索范围' };
  }
  if (state.view === 'feedback') {
    return { title: '反馈洞察', subtitle: '用户反馈是发现知识缺口的起点' };
  }
  return { title: '问答助手', subtitle: '基于可访问知识库检索，并给出可追溯的引用' };
}

function renderView() {
  switch (state.view) {
    case 'home':
      return renderHome();
    case 'tickets':
      return renderTickets();
    case 'history':
      return renderHistory();
    case 'docs':
      return isAdmin() ? renderDocs() : renderDocsReadOnly();
    case 'doc-browse':
      return isAgent() ? renderDocsReadOnly() : renderQA();
    case 'kbs':
      return isAdmin() ? renderKbs() : renderQA();
    case 'accounts':
      return isGlobalAdmin() ? renderAccounts() : renderHome();
    case 'feedback':
      return canViewFeedback() ? renderFeedback() : renderQA();
    default:
      return renderQA();
  }
}

/* ------------------------------
   7.5 首页
   ------------------------------ */

function homeTickets() {
  if (!state.user) return [];
  const base = canViewAllTickets()
    ? state.tickets
    : state.tickets.filter((t) => t.creator === state.user.id);
  const rank = { pending: 0, replied: 1, closed: 2, cancelled: 3 };
  return [...base].sort((a, b) => (
    (rank[a.status] ?? 9) - (rank[b.status] ?? 9)
    || (b.updatedAt || b.createdAt).localeCompare(a.updatedAt || a.createdAt)
  ));
}

function homeHistory() {
  if (!state.user) return [];
  return state.history
    .filter((h) => h.userId === state.user.id)
    .sort((a, b) => b.createdAt.localeCompare(a.createdAt));
}

function renderHome() {
  if (isGlobalAdmin()) return renderGlobalHome();
  const hour = new Date().getHours();
  const greeting = hour < 6 ? '夜深了' : hour < 12 ? '早上好' : hour < 18 ? '下午好' : '晚上好';
  const user = state.user;
  const kbs = accessibleKbs();
  const tickets = homeTickets();
  const pendingCount = tickets.filter((t) => t.status === 'pending').length;
  const openCount = tickets.filter(isOpenTicket).length;
  const history = homeHistory();
  const suggestions = getSuggestions().slice(0, 3);
  const roleHint = isAdmin()
    ? '先看看文档健康和待处理工单，再把用户反馈变成知识补充。'
    : isAgent()
      ? '优先处理待回复工单；用户反馈里往往藏着知识缺口。'
      : '直接提问，或从最近的会话继续；每个回答都能追溯到原文。';

  return `<div class="home-stack">
    <section class="home-hero">
      <div class="home-hero-glow"></div>
      <div class="home-hero-main">
        <div class="home-hero-topline">
          <span class="home-eyebrow">${icon('spark', 14)} ${esc(user.roleLabel)}工作台</span>
          <button class="home-customize" data-action="open-settings" title="打开个性化设置">${icon('settings', 14)} <span>个性化</span></button>
        </div>
        <h2>${greeting}，${esc(user.name)}</h2>
        <p>${roleHint}</p>
        <form class="home-ask" data-form="home-ask">
          <span class="home-ask-icon">${icon('chat', 18)}</span>
          <input name="question" autocomplete="off" placeholder="描述你的问题，例如：部署失败怎么办？" aria-label="输入问题">
          <button class="btn btn-primary" type="submit">提问 ${icon('arrowUpRight', 15)}</button>
        </form>
        ${suggestions.length ? `<div class="home-chips">
          <span class="home-chips-label">试试这样问</span>
          ${suggestions.map((q) => `<button class="home-chip" data-action="ask-suggested" data-question="${esc(q)}">${esc(q)}</button>`).join('')}
        </div>` : ''}
      </div>
      <div class="home-hero-side">
        <div class="home-stat"><span>可访问知识库</span><strong>${kbs.length}</strong><small>跨库检索</small></div>
        <div class="home-stat"><span>${canViewAllTickets() ? '待处理工单' : '进行中的工单'}</span><strong>${canViewAllTickets() ? pendingCount : openCount}</strong><small>${canViewAllTickets() ? '需要你回复' : '等待客服处理'}</small></div>
        <div class="home-stat"><span>未读通知</span><strong>${notificationCount()}</strong><small>${notificationCount() ? '有新动态' : '全部已读'}</small></div>
      </div>
    </section>

    <div class="home-grid">
      <section class="card home-card">
        ${renderHomeCardHead('ticket', canViewAllTickets() ? '工单动态' : '我的工单', canViewAllTickets() ? '待处理优先，按最近更新排序' : '你的提问与客服回复', 'tickets', '查看全部')}
        <div class="home-list">
          ${tickets.length
            ? tickets.slice(0, 3).map((t) => {
              const meta = ticketStatusMeta(t.status);
              return `<button class="home-ticket" data-action="open-ticket" data-id="${t.id}">
                <span class="home-ticket-main"><strong>${esc(t.subject)}</strong><span>${esc(t.id)} · ${esc(t.updatedAt || t.createdAt)}</span></span>
                <span class="badge ${meta.className}">${meta.label}</span>
              </button>`;
            }).join('')
            : `<div class="home-empty">${icon('ticket', 22)}<span>${canViewAllTickets() ? '当前没有待处理工单' : '还没有创建过工单'}</span><button class="link-btn" data-action="nav" data-view="qa">去提问</button></div>`}
        </div>
        <div class="home-status-line">
          <span><i class="health-dot bad"></i>待处理 ${tickets.filter((t) => t.status === 'pending').length}</span>
          <span><i class="health-dot doing"></i>已回复 ${tickets.filter((t) => t.status === 'replied').length}</span>
          <span><i class="health-dot ok"></i>已关闭 ${tickets.filter((t) => t.status === 'closed').length}</span>
        </div>
      </section>

      <section class="card home-card">
        ${renderHomeCardHead('clock', '最近问答', '从历史记录一键回到当时的回答', 'history', '历史记录')}
        <div class="home-list">
          ${history.length
            ? history.slice(0, 3).map((h) => {
              const meta = historyTypeMeta(h);
              return `<button class="home-history-item" data-action="open-history" data-id="${h.id}">
                <span class="home-history-top"><span class="badge ${meta.className}">${meta.label}</span><span>${esc(h.createdAt)}</span></span>
                <strong>${esc(h.question)}</strong>
              </button>`;
            }).join('')
            : `<div class="home-empty">${icon('chat', 22)}<span>还没有问答记录</span><button class="link-btn" data-action="nav" data-view="qa">开始第一问</button></div>`}
        </div>
        <div class="home-status-line"><span>共 ${history.length} 条记录</span><span>历史保存在浏览器本地</span></div>
      </section>

      ${isAdmin() ? renderHomeDocsCard() : renderHomeKbCard(kbs)}
      ${canViewFeedback() ? renderHomeFeedbackCard() : renderHomeQuickCard()}
    </div>
  </div>`;
}

function renderGlobalHome() {
  const hour = new Date().getHours();
  const greeting = hour < 6 ? '夜深了' : hour < 12 ? '早上好' : hour < 18 ? '下午好' : '晚上好';
  const user = state.user;
  const docs = visibleDocs();
  const success = docs.filter((d) => d.status === 'success').length;
  const failed = docs.filter((d) => d.status === 'failed').length;
  const tickets = homeTickets();
  const pendingCount = tickets.filter((t) => t.status === 'pending').length;
  const feedbacks = [...state.feedbacks].sort((a, b) => b.createdAt.localeCompare(a.createdAt));
  const accounts = state.users;
  const roleCount = (role) => accounts.filter((u) => u.roles.includes(role)).length;

  return `<div class="home-stack">
    <section class="home-hero">
      <div class="home-hero-glow"></div>
      <div class="home-hero-main">
        <div class="home-hero-topline">
          <span class="home-eyebrow">${icon('spark', 14)} 全局管理员工作台</span>
          <button class="home-customize" data-action="open-settings" title="打开个性化设置">${icon('settings', 14)} <span>个性化</span></button>
        </div>
        <h2>${greeting}，${esc(user.name)}</h2>
        <p>管理账号与全部知识库，查看全局运行情况。工单仅查看，回复与关闭仍由客服处理。</p>
        <div class="global-hero-actions">
          <button class="home-chip" data-action="nav" data-view="accounts">${icon('user', 14)} 账号与角色</button>
          <button class="home-chip" data-action="nav" data-view="kbs">${icon('layers', 14)} 知识库管理</button>
          <button class="home-chip" data-action="nav" data-view="docs">${icon('file', 14)} 文档管理</button>
          <button class="home-chip" data-action="nav" data-view="tickets">${icon('ticket', 14)} 全部工单</button>
        </div>
      </div>
      <div class="home-hero-side">
        <div class="home-stat"><span>知识库</span><strong>${state.kbs.length}</strong><small>全部范围</small></div>
        <div class="home-stat"><span>文档</span><strong>${docs.length}</strong><small>${success} 已就绪 · ${failed} 失败</small></div>
        <div class="home-stat"><span>待处理工单</span><strong>${pendingCount}</strong><small>只读查看</small></div>
        <div class="home-stat"><span>账号</span><strong>${accounts.length}</strong><small>${roleCount('global_admin')} 全局管理员</small></div>
      </div>
    </section>

    <div class="home-grid">
      ${renderHomeDocsCard()}

      <section class="card home-card">
        ${renderHomeCardHead('ticket', '全部工单', '只读查看；待处理优先，按最近更新排序', 'tickets', '查看全部')}
        <div class="home-list">
          ${tickets.length
            ? tickets.slice(0, 3).map((t) => {
              const meta = ticketStatusMeta(t.status);
              return `<button class="home-ticket" data-action="open-ticket" data-id="${t.id}">
                <span class="home-ticket-main"><strong>${esc(t.subject)}</strong><span>${esc(t.id)} · ${esc(t.updatedAt || t.createdAt)}</span></span>
                <span class="badge ${meta.className}">${meta.label}</span>
              </button>`;
            }).join('')
            : `<div class="home-empty">${icon('ticket', 22)}<span>暂无可查看工单</span></div>`}
        </div>
        <div class="home-status-line">
          <span>${icon('lock', 12)} 全局管理员工单只读</span>
          <span>待处理 ${pendingCount}</span>
        </div>
      </section>

      ${renderHomeFeedbackCard()}

      <section class="card home-card">
        ${renderHomeCardHead('user', '账号与角色', `${accounts.length} 个账号 · ${roleCount('admin')} 个知识库管理员`, 'accounts', '管理')}
        <div class="home-list">
          ${accounts.slice(0, 3).map((u) => `<button class="home-account" data-action="nav" data-view="accounts">
            <span class="avatar xs" style="background:${u.color}">${u.initials}</span>
            <span class="home-account-main"><strong>${esc(u.name)}</strong><span>${esc(u.email)}</span></span>
            <span class="mini-badge">${esc(u.roleLabel)}</span>
          </button>`).join('')}
        </div>
        <div class="home-status-line"><span>全局管理员 ${roleCount('global_admin')}</span><span>客服 ${roleCount('agent')}</span><span>知识库管理员 ${roleCount('admin')}</span></div>
      </section>
    </div>
  </div>`;
}

function renderHomeCardHead(iconName, title, subtitle, view, linkLabel) {
  return `<div class="home-card-head">
    <div class="home-card-title"><span class="home-card-icon">${icon(iconName, 17)}</span><div><h3>${esc(title)}</h3><p>${esc(subtitle)}</p></div></div>
    <button class="link-btn" data-action="nav" data-view="${view}">${esc(linkLabel)} ${icon('chevronRight', 14)}</button>
  </div>`;
}

function renderHomeDocsCard() {
  const docs = visibleDocs();
  const success = docs.filter((d) => d.status === 'success').length;
  const parsing = docs.filter((d) => d.status === 'parsing' || d.status === 'pending').length;
  const failed = docs.filter((d) => d.status === 'failed').length;
  const pct = docs.length ? Math.round((success / docs.length) * 100) : 0;
  return `<section class="card home-card">
    ${renderHomeCardHead('file', '文档健康', `${success}/${docs.length} 份文档可被检索`, 'docs', '文档管理')}
    <div class="home-health">
      <div class="home-health-top"><strong>${pct}%</strong><span>解析就绪率</span></div>
      <div class="home-health-bar"><span style="width:${pct}%"></span></div>
      <div class="home-health-legend">
        <span><i class="health-dot ok"></i>已就绪 ${success}</span>
        <span><i class="health-dot doing"></i>解析中 ${parsing}</span>
        <span><i class="health-dot bad"></i>失败 ${failed}</span>
      </div>
    </div>
    <div class="home-card-foot">
      <button class="btn ${failed ? 'btn-secondary' : 'btn-ghost'} btn-sm" data-action="home-docs" data-status="${failed ? 'failed' : 'all'}">${failed ? `${icon('alert', 14)} 处理 ${failed} 份失败文档` : `${icon('upload', 14)} 上传新文档`}</button>
      ${failed ? '' : '<span class="home-foot-note">全部文档状态正常</span>'}
    </div>
  </section>`;
}

function renderHomeKbCard(kbs) {
  return `<section class="card home-card">
    ${renderHomeCardHead('layers', '我的知识范围', '检索只会在这些知识库内进行', 'qa', '去提问')}
    <div class="home-kb-list">
      ${kbs.length
        ? kbs.map((kb) => {
          const count = state.docs.filter((d) => d.kbId === kb.id && d.status === 'success').length;
          return `<div class="home-kb">
            <span class="home-kb-icon" style="background:${kb.color}1a;color:${kb.color}">${icon(kb.icon || 'book', 17)}</span>
            <span class="home-kb-main"><strong>${esc(kb.name)}</strong><span>${count} 份可用文档</span></span>
            <span class="badge badge-neutral">可检索</span>
          </div>`;
        }).join('')
        : `<div class="home-empty">${icon('lock', 22)}<span>暂无可访问知识库</span><small>请联系管理员为你开通权限</small></div>`}
    </div>
    <p class="home-foot-note">${icon('shield', 13)} 权限隔离：不会检索未授权的文档</p>
  </section>`;
}

function renderHomeFeedbackCard() {
  const all = [...state.feedbacks].sort((a, b) => b.createdAt.localeCompare(a.createdAt));
  const ups = all.filter((f) => f.type === 'up').length;
  const downs = all.filter((f) => f.type === 'down').length;
  const rate = all.length ? Math.round((ups / all.length) * 100) : 0;
  return `<section class="card home-card">
    ${renderHomeCardHead('spark', '最近反馈', `有帮助率 ${rate}% · ${downs} 条待改进`, 'feedback', '反馈洞察')}
    <div class="home-list">
      ${all.length
        ? all.slice(0, 2).map((f) => {
          const u = getUserById(f.userId);
          return `<button class="home-feedback" data-action="open-feedback" data-id="${f.id}">
            <span class="feedback-pill ${f.type}">${f.type === 'up' ? icon('thumbUp', 13) : icon('thumbDown', 13)} ${f.type === 'up' ? '有帮助' : '没帮助'}</span>
            <span class="home-feedback-main"><strong>${esc(f.question || '（未记录问题）')}</strong><span>${esc(u?.name || '匿名用户')}${f.reason ? ` · ${esc(f.reason)}` : ''} · ${esc(f.createdAt)}</span></span>
          </button>`;
        }).join('')
        : `<div class="home-empty">${icon('spark', 22)}<span>还没有用户反馈</span></div>`}
    </div>
  </section>`;
}

function renderHomeQuickCard() {
  const items = [
    { action: 'nav', view: 'qa', icon: 'chat', title: '发起提问', desc: '检索知识库并给出带引用的回答' },
    { action: 'open-search', icon: 'search', title: '全局搜索', desc: '搜文档或直接提问', kbd: '⌘K' },
    { action: 'nav', view: 'tickets', icon: 'ticket', title: '我的工单', desc: '查看进度与客服回复' },
    { action: 'open-settings', icon: 'settings', title: '个性化设置', desc: '背景色调、主题色与默认页面' },
    { action: 'open-guide', icon: 'help', title: '演示指南', desc: '查看完整演示路径' },
  ];
  return `<section class="card home-card">
    ${renderHomeCardHead('spark', '快捷操作', '常用入口，少点几下', 'qa', '去提问')}
    <div class="home-quick-list">
      ${items.map((item) => `<button class="home-quick" data-action="${item.action}"${item.view ? ` data-view="${item.view}"` : ''}>
        <span class="home-quick-icon">${icon(item.icon, 17)}</span>
        <span class="home-quick-main"><strong>${item.title}</strong><span>${item.desc}</span></span>
        ${item.kbd ? `<kbd>${item.kbd}</kbd>` : icon('chevronRight', 15)}
      </button>`).join('')}
    </div>
  </section>`;
}

/* ------------------------------
   8. 问答
   ------------------------------ */

function renderQA() {
  const kbs = accessibleKbs();
  const suggestions = getSuggestions();
  const msgs = state.qa.messages;
  const busy = state.qa.processing || state.qa.streaming;

  return `<div class="qa-layout">
    <section class="chat-panel card">
      <div class="chat-head">
        <div class="chat-head-main">
          <div class="assistant-orb">${icon('spark', 20)}</div>
          <div>
            <div class="chat-title-row"><h2>知航助手</h2><span class="beta-pill">Beta</span></div>
            <p>在你有权访问的 ${kbs.length} 个知识库中检索证据</p>
          </div>
        </div>
        <div class="chat-head-actions">
          <div class="thread-menu-wrap">
            <button class="btn btn-ghost btn-sm" data-action="toggle-threads" title="最近会话" ${busy ? 'disabled' : ''}>${icon('clock', 15)} <span class="threads-label">会话</span> <span class="thread-count">${(state.threadsByUser[state.user.id] || []).length}</span></button>
            ${state.threadMenuOpen ? renderThreadMenu() : ''}
          </div>
          <button class="btn btn-secondary btn-sm" data-action="new-thread" title="新会话" ${busy ? 'disabled' : ''}>${icon('plus', 15)} <span class="new-thread-label">新会话</span></button>
        </div>
      </div>
      <div class="scope-strip">
        <span class="scope-label">检索范围</span>
        ${kbs.length
          ? kbs.map((kb) => `<span class="kb-chip"><span class="dot" style="background:${kb.color}"></span>${esc(kb.name)}</span>`).join('')
          : '<span class="kb-chip muted">暂无可访问知识库</span>'}
        <span class="scope-note">跨库检索 · 自动标注来源</span>
      </div>
      <div class="chat-scroll" id="chat-scroll" role="log" aria-live="polite" aria-relevant="additions">
        ${msgs.length ? msgs.map(renderMessage).join('') : renderWelcome(suggestions)}
        ${state.qa.processing ? renderTyping() : ''}
      </div>
      <div class="composer-wrap">
        ${state.qa.pendingClarification
          ? `<div class="composer-pending">${icon('help', 14)} 等待补充：${esc(state.qa.pendingClarification.question)}</div>`
          : ''}
        ${state.qa.lastExchange && !state.qa.pendingClarification
          ? `<div class="followup-chip">${icon('chat', 13)} 追问时会参考上一问：${esc(shorten(state.qa.lastExchange.topicQuestion || state.qa.lastExchange.question, 26))}<button type="button" class="followup-clear" data-action="clear-followup" title="关闭追问上下文">${icon('close', 12)}</button></div>`
          : ''}
        <form class="composer" data-form="ask">
          <textarea id="qa-input" data-autosize rows="1" aria-label="输入问题" placeholder="${state.qa.streaming ? '正在生成回答…' : (state.qa.pendingClarification ? '补充环境或版本信息…' : (state.qa.lastExchange ? '继续追问（会参考上一问），或描述新的问题…' : '描述你的问题，例如：测试环境部署失败，服务起不来怎么办？'))}" ${busy ? 'disabled' : ''}>${esc(state.qaDraft)}</textarea>
          <div class="composer-actions">
            <button type="button" class="btn btn-ghost btn-sm" data-action="open-create-ticket" title="转人工" ${busy ? 'disabled' : ''}>${icon('ticket', 15)} <span class="transfer-label">转人工</span></button>
            <button type="submit" class="btn btn-primary btn-icon" ${busy ? 'disabled' : ''} title="发送">${icon('send', 17)}</button>
          </div>
        </form>
        <div class="composer-foot"><span>Enter 发送 · Shift + Enter 换行</span><span>回答会附原文引用；无依据时会明确拒答</span></div>
      </div>
    </section>
    <aside class="qa-rail">
      <div class="rail-card">
        <div class="rail-head"><h3>可访问知识库</h3><span class="rail-count">${kbs.length}</span></div>
        <div class="rail-kb-list">
          ${kbs.length
            ? kbs.map((kb) => `<div class="rail-kb">
                <span class="rail-kb-icon" style="background:${kb.color}1a;color:${kb.color}">${icon(kb.icon || 'book', 17)}</span>
                <div><strong>${esc(kb.name)}</strong><span>${state.docs.filter((d) => d.kbId === kb.id && d.status === 'success').length} 份可用文档</span></div>
              </div>`).join('')
            : '<div class="empty-mini">暂无可访问知识库</div>'}
        </div>
        <p class="rail-note">${icon('shield', 13)} 检索只会在这些知识库内进行。</p>
      </div>
      <div class="rail-card">
        <div class="rail-head"><h3>试试这样问</h3><span class="rail-count">${suggestions.length}</span></div>
        <p class="rail-sub">来自可访问知识库的高频问题</p>
        <div class="suggest-list">
          ${suggestions.length
            ? suggestions.map((q) => `<button class="suggest-item" data-action="ask-suggested" data-question="${esc(q)}"><span>${esc(q)}</span>${icon('arrowUpRight', 14)}</button>`).join('')
            : '<div class="empty-mini">暂无可推荐问题</div>'}
        </div>
      </div>
      <div class="rail-card rail-tip">
        <div class="tip-icon">${icon('shield', 20)}</div>
        <h3>回答规则</h3>
        <ul>
          <li>只依据检索到的文档片段回答</li>
          <li>证据不足时明确拒答，不编造步骤</li>
          <li>范围内无证据会自动创建工单</li>
          <li>最多追问一次，不做长期上下文</li>
        </ul>
      </div>
    </aside>
  </div>`;
}

function renderWelcome(suggestions) {
  const user = state.user;
  const kbs = accessibleKbs();
  return `<div class="welcome">
    <div class="welcome-orb">${icon('spark', 26)}</div>
    <p class="eyebrow indigo">Knowledge assistant</p>
    <h2>你好，${esc(user.name)}</h2>
    <p class="welcome-sub">我会在你有权访问的 ${kbs.length} 个知识库中查找依据。找不到足够证据时，我会明确拒答，必要时帮你转人工。</p>
    <div class="welcome-kbs">${kbs.map((kb) => `<span class="kb-chip"><span class="dot" style="background:${kb.color}"></span>${esc(kb.name)}</span>`).join('')}</div>
    ${suggestions.length
      ? `<div class="suggest-grid">
          ${suggestions.map((q, i) => `<button class="suggest-card" data-action="ask-suggested" data-question="${esc(q)}">
            <span class="suggest-index">0${i + 1}</span>
            <span class="suggest-text">${esc(q)}</span>
            <span class="suggest-arrow">${icon('arrowUpRight', 16)}</span>
          </button>`).join('')}
        </div>`
      : '<div class="empty-mini">暂无可推荐问题，直接描述你的问题即可。</div>'}
    <p class="welcome-note">从一个高频问题开始，或直接描述你的问题。所有回答都会附引用来源。</p>
  </div>`;
}

function renderMessage(m) {
  if (m.role === 'user') {
    return `<div class="msg user">
      <div class="msg-avatar user-avatar" style="background:${state.user.color}">${state.user.initials}</div>
      <div class="msg-body"><div class="user-bubble">${esc(m.text)}</div><div class="msg-time">${m.time}</div></div>
    </div>`;
  }
  const p = m.payload || {};
  if (p.type === 'clarify') return renderClarify(m);
  if (p.type === 'refusal') return renderRefusal(m);
  if (p.type === 'ticket') return renderTicketMessage(m);
  return renderAnswer(m);
}

function assistantShell(m, body) {
  return `<div class="msg assistant">
    <div class="msg-avatar assistant-avatar">${icon('spark', 16)}</div>
    <div class="msg-body">
      <div class="msg-meta"><strong>知航助手</strong><span>${m.time}</span>${m.payload?.cached ? '<span class="cache-pill">缓存命中</span>' : ''}${m.payload?.contextUsed ? '<span class="context-pill">基于上一问</span>' : ''}</div>
      ${body}
    </div>
  </div>`;
}

function relatedQuestionsFor(m) {
  const p = m.payload || {};
  const kbIds = (p.citations || []).map((c) => c.kbId);
  const current = normalize(precedingUserQuestion(m));
  const pool = kbIds.length
    ? FAQ_CATALOG.filter((item) => kbIds.includes(item.kbId))
    : FAQ_CATALOG;
  return pool
    .filter((item) => normalize(item.q) !== current)
    .sort((a, b) => b.frequency - a.frequency)
    .slice(0, 3)
    .map((item) => item.q);
}

function isLatestMessage(m) {
  return state.qa.messages[state.qa.messages.length - 1] === m;
}

function homeActionButton() {
  return `<button class="action-btn home-action" data-action="go-home" title="返回首页工作台">${icon('home', 15)} 返回首页</button>`;
}

function renderStreamingAnswer(m) {
  const p = m.payload;
  const weak = p.type === 'weak';
  const displayed = m.streamedText || '';
  return `<div class="answer-card is-streaming ${weak ? 'is-weak' : ''}">
    <div class="answer-head">
      <span class="badge ${weak ? 'badge-warning' : 'badge-success'}">${weak ? '证据不足' : '正在回答'}</span>
      <span class="confidence">${confidenceLabel(p.confidence)}</span>
      <span class="stream-status"><span class="typing-dots"><i></i><i></i><i></i></span>生成中</span>
    </div>
    <div class="answer-text" id="stream-text-${m.id}">${displayed ? richText(displayed) : '<p class="stream-placeholder">正在整理回答与引用…</p>'}</div>
    <div class="answer-actions">
      <button class="action-btn" data-action="stop-stream" data-msg="${m.id}">${icon('stop', 15)} 停止生成</button>
    </div>
  </div>`;
}

function renderAnswer(m) {
  const p = m.payload;
  if (m.streaming) return assistantShell(m, renderStreamingAnswer(m));
  const weak = p.type === 'weak';
  const related = relatedQuestionsFor(m);
  const displayed = m.stopped ? (m.streamedText || '') : (p.answer || '');
  const body = `<div class="answer-card ${weak ? 'is-weak' : ''} ${m.stopped ? 'is-stopped' : ''}">
    <div class="answer-head">
      <span class="badge ${weak ? 'badge-warning' : 'badge-success'}">${weak ? '证据不足' : '有据回答'}</span>
      <span class="confidence">${confidenceLabel(p.confidence)}</span>
      ${m.stopped ? '<span class="mini-badge mini-warning">已停止生成</span>' : ''}
      ${p.citations?.length
        ? `<button class="answer-source source-btn" data-action="scroll-citations" data-msg="${m.id}" title="查看引用片段">${p.citations.length} 个引用片段</button>`
        : '<span class="answer-source">0 个引用片段</span>'}
    </div>
    ${weak ? `<div class="weak-banner">${icon('alert', 16)} 证据只覆盖了部分问题，未给出完整操作步骤。</div>` : ''}
    <div class="answer-text">${richText(displayed)}</div>
    ${p.citations?.length ? `<div class="inline-sources"><span>参考</span>${p.citations.map((c, i) => `<button class="inline-cite" data-action="open-citation" data-doc="${c.docId}" data-section="${esc(c.section)}" data-version="${esc(c.version)}">[${i + 1}] ${esc(c.docTitle)}</button>`).join('')}</div>` : ''}
    ${p.citations?.length ? `<div id="citations-${m.id}">${renderCitations(p.citations)}</div>` : ''}
    ${p.workflow?.length ? renderWorkflow(p.workflow) : ''}
    ${related.length ? `<div class="related-questions"><span>你可能还问</span>${related.map((q) => `<button class="quick-chip" data-action="ask-suggested" data-question="${esc(q)}">${esc(q)}</button>`).join('')}</div>` : ''}
    <div class="answer-actions">
      <button class="action-btn ${m.feedback === 'up' ? 'active' : ''}" data-action="feedback-up" data-msg="${m.id}" title="${m.feedback === 'up' ? '再次点击取消' : '有帮助'}">${icon('thumbUp', 16)} 有帮助</button>
      <button class="action-btn ${m.feedback === 'down' ? 'active down' : ''}" data-action="feedback-down" data-msg="${m.id}" title="${m.feedback === 'down' ? '再次点击取消' : '没帮助'}">${icon('thumbDown', 16)} 没帮助</button>
      <span class="action-sep"></span>
      <button class="action-btn ${weak ? 'prominent' : ''}" data-action="transfer-ticket" data-msg="${m.id}">${icon('ticket', 16)} 转人工</button>
      <button class="action-btn" data-action="copy-answer" data-msg="${m.id}">${icon('copy', 15)} 复制</button>
      <button class="action-btn" data-action="regenerate-answer" data-msg="${m.id}">${icon('refresh', 15)} 重新生成</button>
      ${m.feedback ? '<span class="feedback-done">再次点击可取消</span>' : ''}
      ${isLatestMessage(m) ? homeActionButton() : ''}
    </div>
  </div>`;
  return assistantShell(m, body);
}

function renderRefusal(m) {
  const p = m.payload;
  const out = p.scope === 'out';
  const body = `<div class="answer-card refusal-card ${out ? 'is-out' : ''}">
    <div class="answer-head">
      <span class="badge ${out ? 'badge-neutral' : 'badge-danger'}">${out ? '范围外问题' : '无法可靠回答'}</span>
      <span class="confidence">${out ? '未创建工单' : (p.merged ? '已合并到未关闭工单' : '已自动转人工')}</span>
    </div>
    <div class="answer-text">${richText(p.answer)}</div>
    ${p.workflow?.length ? renderWorkflow(p.workflow) : ''}
    ${p.ticket ? renderTicketCallout(p.ticket, p.merged) : ''}
    <div class="answer-actions">
      ${out
        ? `<button class="action-btn" data-action="focus-composer">${icon('chat', 16)} 换个问法</button>`
        : `<button class="action-btn" data-action="open-ticket" data-id="${p.ticket?.id}">${icon('ticket', 16)} 查看工单</button>`}
      ${isLatestMessage(m) ? homeActionButton() : ''}
    </div>
  </div>`;
  return assistantShell(m, body);
}

function renderClarify(m) {
  const p = m.payload;
  const body = `<div class="answer-card clarify-card">
    <div class="answer-head"><span class="badge badge-info">需要补充信息</span><span class="confidence">最多追问一次</span></div>
    <div class="answer-text">${richText(p.question)}</div>
    <div class="quick-replies">${(p.quickReplies || []).map((q) => `<button class="quick-chip" data-action="quick-reply" data-text="${esc(q)}">${esc(q)}</button>`).join('')}</div>
    <div class="clarify-note">补充后我会重新检索；如果仍不足，会明确拒答或建议转人工。</div>
    <div class="clarify-actions"><button class="link-btn" data-action="skip-clarification">${icon('arrowRight', 14)} 跳过澄清，按原问题检索</button></div>
    ${isLatestMessage(m) ? `<div class="answer-actions">${homeActionButton()}</div>` : ''}
  </div>`;
  return assistantShell(m, body);
}

function renderTicketMessage(m) {
  const p = m.payload;
  return `<div class="ticket-message">
    <span class="ticket-message-icon">${icon('ticket', 20)}</span>
    <div class="ticket-message-main"><strong>已创建工单 ${p.ticket.id}</strong><span>${esc(p.ticket.subject)}</span></div>
    <button class="btn btn-sm btn-secondary" data-action="open-ticket" data-id="${p.ticket.id}">查看工单</button>
  </div>`;
}

function renderTicketCallout(ticket, merged) {
  return `<div class="ticket-callout">
    <span class="ticket-callout-icon">${icon('ticket', 18)}</span>
    <div class="ticket-callout-main"><strong>${merged ? '相似问题已合并到工单' : '已自动创建工单'} ${ticket.id}</strong><span>客服会在工单中看到原始问题和检索上下文。</span></div>
    <button class="btn btn-sm btn-secondary" data-action="open-ticket" data-id="${ticket.id}">查看</button>
  </div>`;
}

function renderCitations(citations) {
  return `<div class="citations">
    <div class="citations-head"><span>引用来源</span><span>${citations.length} 个片段</span></div>
    ${citations.map((c) => {
      const st = citationStatus(c);
      return `<button type="button" class="citation" data-action="open-citation" data-doc="${c.docId}" data-section="${esc(c.section)}" data-version="${esc(c.version)}">
        <span class="citation-type">${icon('file', 18)}</span>
        <span class="citation-main">
          <span class="citation-title">${esc(c.docTitle)} <span class="kb-chip sm"><span class="dot" style="background:${kbColor(c.kbId)}"></span>${esc(c.kbName)}</span></span>
          <span class="citation-section">${esc(c.section)}${c.page ? ` · 第 ${c.page} 页` : ''}</span>
          <span class="citation-snippet">${esc(c.snippet)}</span>
        </span>
        <span class="citation-side">${st ? `<span class="mini-badge ${st.className}">${st.label}</span>` : ''}${icon('arrowUpRight', 15)}</span>
      </button>`;
    }).join('')}
  </div>`;
}

function renderWorkflow(steps) {
  const total = steps.reduce((sum, s) => sum + (s.ms || 0), 0);
  return `<details class="workflow">
    <summary><span class="workflow-icon">${icon('spark', 14)}</span> 检索过程 <span class="workflow-total">${steps.length} 步 · ${(total / 1000).toFixed(2)}s</span><span class="workflow-chevron">${icon('chevronDown', 14)}</span></summary>
    <div class="workflow-steps">
      ${steps.map((s) => `<div class="workflow-step">
        <span class="step-marker ${s.status || 'done'}">${s.status === 'warn' ? icon('alert', 12) : s.status === 'info' ? icon('clock', 12) : icon('check', 12)}</span>
        <span class="step-body"><strong>${esc(s.label)}</strong><span>${esc(s.detail)}</span></span>
        <span class="step-ms">${s.ms || 0}ms</span>
      </div>`).join('')}
    </div>
  </details>`;
}

function renderTyping() {
  return `<div class="msg assistant typing">
    <div class="msg-avatar assistant-avatar">${icon('spark', 16)}</div>
    <div class="msg-body"><div class="typing-card"><span class="typing-dots"><i></i><i></i><i></i></span><span>正在检索知识库并判断证据…</span></div></div>
  </div>`;
}

/* ------------------------------
   9. 文档管理
   ------------------------------ */

function renderDocs() {
  const kbs = adminKbs();
  if (!kbs.length) {
    return `<div class="empty-state card">${icon('layers', 28)}<h3>还没有可管理的知识库</h3><p>创建一个知识库后即可上传文档。</p><button class="btn btn-primary" data-action="open-create-kb">${icon('plus', 16)} 新建知识库</button></div>`;
  }

  const filter = state.docsFilter;
  const all = visibleDocs();
  const filtered = all.filter((d) => (
    (filter.kb === 'all' || d.kbId === filter.kb)
    && docMatchesStatus(d, filter.status)
    && (!filter.q || `${d.title} ${d.type}`.toLowerCase().includes(filter.q.toLowerCase()))
  ));

  const counts = {
    success: all.filter((d) => d.status === 'success').length,
    parsing: all.filter((d) => d.status === 'parsing' || d.status === 'pending').length,
    failed: all.filter((d) => d.status === 'failed').length,
  };
  const targetKbId = filter.kb !== 'all' && kbs.some((kb) => kb.id === filter.kb)
    ? filter.kb
    : kbs[0].id;

  const stat = (status, label, value, iconName, tone = '') => `<button class="doc-stat ${tone} ${filter.status === status ? 'active' : ''}" data-action="doc-stat" data-status="${status}">
    <span class="doc-stat-icon">${icon(iconName, 17)}</span>
    <span class="doc-stat-main"><strong>${value}</strong><span>${label}</span></span>
  </button>`;

  return `<div class="page-stack">
    <div class="page-head">
      <div><h2>文档列表</h2><p>上传后自动解析、清洗、切片并索引；替换或删除会同步失效检索缓存。</p></div>
    </div>

    <div class="doc-stats">
      ${stat('all', '全部文档', all.length, 'file')}
      ${stat('success', '已就绪', counts.success, 'check', 'ok')}
      ${stat('parsing', '解析中 / 等待中', counts.parsing, 'clock', 'doing')}
      ${stat('failed', '解析失败', counts.failed, 'alert', 'bad')}
    </div>

    <div class="doc-dropzone" id="doc-dropzone" data-action="open-upload">
      <span class="doc-dropzone-icon">${icon('upload', 22)}</span>
      <div class="doc-dropzone-main">
        <strong>拖拽文件到这里，或选择文件上传</strong>
        <span>支持 PDF / DOCX / MD · 单文件 ≤ 50MB · ≤ 300 页 · 可一次选择多个文件</span>
      </div>
      <div class="doc-dropzone-actions">
        <label class="upload-kb-field"><span>上传到</span>
          <select id="upload-kb" class="select-sm">
            ${kbs.map((kb) => `<option value="${kb.id}" ${kb.id === targetKbId ? 'selected' : ''}>${esc(kb.name)}</option>`).join('')}
          </select>
        </label>
        <button class="btn btn-ghost btn-sm" data-action="simulate-upload">${icon('spark', 15)} 模拟上传</button>
        <button class="btn btn-primary btn-sm" data-action="open-upload">${icon('upload', 15)} 选择文件</button>
      </div>
      <input type="file" id="doc-file" accept=".pdf,.md,.docx" multiple hidden>
    </div>

    ${renderUploadQueue()}

    <div class="toolbar card">
      <div class="filter-chips">
        <button class="filter-chip ${filter.kb === 'all' ? 'active' : ''}" data-action="filter-doc-kb" data-kb="all">全部</button>
        ${kbs.map((kb) => `<button class="filter-chip ${filter.kb === kb.id ? 'active' : ''}" data-action="filter-doc-kb" data-kb="${kb.id}"><span class="dot" style="background:${kb.color}"></span>${esc(kb.name)}</button>`).join('')}
      </div>
      <div class="toolbar-right">
        <div class="search-box">${icon('search', 16)}<input id="doc-search" data-filter="doc-search" placeholder="搜索文档名称…" value="${esc(filter.q)}"></div>
        <select id="doc-status" data-filter="doc-status" class="select-sm">
          <option value="all" ${filter.status === 'all' ? 'selected' : ''}>全部状态</option>
          <option value="success" ${filter.status === 'success' ? 'selected' : ''}>已就绪</option>
          <option value="parsing" ${filter.status === 'parsing' ? 'selected' : ''}>解析中 / 等待中</option>
          <option value="failed" ${filter.status === 'failed' ? 'selected' : ''}>解析失败</option>
        </select>
      </div>
    </div>

    <div class="table-card card doc-table">
      <div class="table-scroll">
        <table>
          <thead><tr><th>文档</th><th>知识库</th><th>类型</th><th>版本</th><th>状态</th><th>负责人</th><th>更新时间</th><th class="right">操作</th></tr></thead>
          <tbody>${filtered.length
            ? filtered.map(renderDocRow).join('')
            : `<tr><td colspan="8"><div class="empty-row">${icon('search', 20)} 没有匹配的文档</div></td></tr>`}</tbody>
        </table>
      </div>
    </div>
    <div class="doc-cards">
      ${filtered.length
        ? filtered.map(renderDocCard).join('')
        : `<div class="empty-state card">${icon('search', 26)}<h3>没有匹配的文档</h3><p>换个关键词、知识库或状态试试。</p></div>`}
    </div>
  </div>`;
}

function docMatchesStatus(doc, status) {
  if (status === 'all') return true;
  if (status === 'parsing') return doc.status === 'parsing' || doc.status === 'pending';
  return doc.status === status;
}

function renderUploadQueue() {
  const queue = state.uploadQueue || [];
  if (!queue.length) return '';
  const active = queue.filter((q) => q.status === 'queued' || q.status === 'parsing').length;
  const done = queue.filter((q) => q.status === 'success' || q.status === 'failed').length;
  const meta = {
    queued: { label: '等待解析', className: 'status-pending' },
    parsing: { label: '解析中', className: 'status-parsing' },
    success: { label: '已就绪', className: 'status-success' },
    failed: { label: '解析失败', className: 'status-failed' },
  };
  return `<div class="card upload-queue">
    <div class="upload-queue-head">
      <div><strong>上传队列</strong><span>${active ? `${active} 个处理中` : '全部处理完成'}${done ? ` · ${done} 个已结束` : ''}</span></div>
      <button class="link-btn" data-action="clear-upload-queue" ${done ? '' : 'disabled'}>清除已结束</button>
    </div>
    <div class="upload-queue-list">
      ${queue.map((q) => {
        const m = meta[q.status] || meta.queued;
        return `<div class="upload-item">
          <span class="upload-item-icon">${icon('file', 16)}</span>
          <div class="upload-item-main">
            <div class="upload-item-top"><strong>${esc(q.name)}</strong><span class="status-badge ${m.className}">${q.status === 'parsing' ? '<span class="spinner"></span>' : '<span class="dot"></span>'}${m.label}</span></div>
            <div class="upload-progress"><span class="upload-progress-fill ${q.status}" id="upload-progress-${q.id}" style="width:${q.progress}%"></span></div>
            <div class="upload-item-meta"><span>${esc(q.sizeText || '')} · ${esc(q.kbName || '')}</span><span id="upload-progress-text-${q.id}">${q.status === 'success' ? '已完成' : q.status === 'failed' ? '可重试或删除' : `${q.progress}%`}</span></div>
          </div>
          ${q.status === 'failed' ? `<button class="icon-btn" data-action="upload-retry" data-id="${q.id}" title="重试解析">${icon('refresh', 15)}</button>` : ''}
          ${q.status === 'success' || q.status === 'failed'
            ? `<button class="icon-btn" data-action="dismiss-upload" data-id="${q.id}" title="从队列移除">${icon('close', 15)}</button>`
            : ''}
        </div>`;
      }).join('')}
    </div>
  </div>`;
}

function docActionsFor(doc) {
  const actions = [];
  if (doc.status === 'failed') {
    actions.push(iconAction('retry', 'refresh', '重试', 'doc-action', doc.id));
    actions.push(iconAction('view', 'eye', '查看错误', 'open-doc', doc.id));
    actions.push(iconAction('delete', 'trash', '删除', 'doc-action', doc.id, 'danger'));
  } else if (doc.status === 'success') {
    actions.push(iconAction('reindex', 'refresh', '重新索引', 'doc-action', doc.id));
    actions.push(iconAction('replace', 'replace', '替换', 'doc-action', doc.id));
    actions.push(iconAction('delete', 'trash', '删除', 'doc-action', doc.id, 'danger'));
  } else {
    actions.push(iconAction('view', 'eye', '查看', 'open-doc', doc.id));
  }
  return actions;
}

function renderDocsReadOnly() {
  const filter = state.docsFilter;
  const all = accessibleDocs();
  const filtered = all.filter((d) => (
    (filter.kb === 'all' || d.kbId === filter.kb)
    && docMatchesStatus(d, filter.status)
    && (!filter.q || `${d.title} ${d.type}`.toLowerCase().includes(filter.q.toLowerCase()))
  ));
  return `<div class="page-stack">
    <div class="page-head">
      <div><h2>文档浏览</h2><p>只读查看你有权访问的文档、章节与引用说明，不能上传、替换或删除。</p></div>
      <div class="page-actions"><span class="mini-badge">${icon('lock', 12)} 只读</span></div>
    </div>
    <div class="summary-line">共 ${all.length} 份文档 · ${all.filter((d) => d.status === 'success').length} 已就绪 · 仅展示你可访问的知识库</div>
    <div class="toolbar card">
      <div class="filter-chips">
        <button class="filter-chip ${filter.kb === 'all' ? 'active' : ''}" data-action="filter-doc-kb" data-kb="all">全部</button>
        ${accessibleKbs().map((kb) => `<button class="filter-chip ${filter.kb === kb.id ? 'active' : ''}" data-action="filter-doc-kb" data-kb="${kb.id}"><span class="dot" style="background:${kb.color}"></span>${esc(kb.name)}</button>`).join('')}
      </div>
      <div class="toolbar-right">
        <div class="search-box">${icon('search', 16)}<input id="doc-search" data-filter="doc-search" placeholder="搜索文档名称…" value="${esc(filter.q)}"></div>
        <select id="doc-status" data-filter="doc-status" class="select-sm">
          <option value="all" ${filter.status === 'all' ? 'selected' : ''}>全部状态</option>
          <option value="success" ${filter.status === 'success' ? 'selected' : ''}>已就绪</option>
          <option value="parsing" ${filter.status === 'parsing' ? 'selected' : ''}>解析中 / 等待中</option>
          <option value="failed" ${filter.status === 'failed' ? 'selected' : ''}>解析失败</option>
        </select>
      </div>
    </div>
    <div class="table-card card doc-table">
      <div class="table-scroll"><table>
        <thead><tr><th>文档</th><th>知识库</th><th>类型</th><th>版本</th><th>状态</th><th>负责人</th><th>更新时间</th><th class="right">操作</th></tr></thead>
        <tbody>${filtered.length
          ? filtered.map((doc) => {
            const kb = getKbById(doc.kbId);
            const owner = getUserById(doc.owner);
            return `<tr>
              <td><button class="doc-name" data-action="open-doc" data-id="${doc.id}"><span class="file-icon ${doc.type.toLowerCase()}">${icon('file', 17)}</span><span><strong>${esc(doc.title)}</strong><small>${esc(doc.size)}</small></span></button></td>
              <td>${kb ? `<span class="kb-chip sm"><span class="dot" style="background:${kb.color}"></span>${esc(kb.name)}</span>` : '—'}</td>
              <td><span class="type-pill">${esc(doc.type)}</span></td>
              <td class="mono muted">${esc(doc.version)}</td>
              <td>${renderDocStatus(doc.status)}</td>
              <td>${esc(owner?.name || '—')}</td>
              <td class="muted nowrap">${esc(doc.updatedAt)}</td>
              <td><div class="row-actions"><button class="icon-btn" data-action="open-doc" data-id="${doc.id}" title="查看">${icon('eye', 16)}</button></div></td>
            </tr>`;
          }).join('')
          : `<tr><td colspan="8"><div class="empty-row">${icon('search', 20)} 没有匹配的文档</div></td></tr>`}</tbody>
      </table></div>
    </div>
    <div class="doc-cards">
      ${filtered.length
        ? filtered.map((doc) => `<article class="doc-card card">
            <button class="doc-card-main" data-action="open-doc" data-id="${doc.id}">
              <span class="file-icon ${doc.type.toLowerCase()}">${icon('file', 18)}</span>
              <span class="doc-card-title"><strong>${esc(doc.title)}</strong><span>${esc(doc.type)} · ${esc(doc.size)}</span></span>
              ${renderDocStatus(doc.status)}
            </button>
            <div class="doc-card-actions"><button class="link-btn" data-action="open-doc" data-id="${doc.id}">${icon('eye', 14)} 查看详情</button><span class="muted">只读</span></div>
          </article>`).join('')
        : `<div class="empty-state card">${icon('search', 26)}<h3>没有匹配的文档</h3><p>换个关键词或知识库试试。</p></div>`}
    </div>
  </div>`;
}

function renderDocRow(doc) {
  const kb = getKbById(doc.kbId);
  const owner = getUserById(doc.owner);
  return `<tr>
    <td><button class="doc-name" data-action="open-doc" data-id="${doc.id}"><span class="file-icon ${doc.type.toLowerCase()}">${icon('file', 17)}</span><span><strong>${esc(doc.title)}</strong><small>${esc(doc.size)}${doc.pages ? ` · ${doc.pages} 页` : ''}</small></span></button></td>
    <td>${kb ? `<span class="kb-chip sm"><span class="dot" style="background:${kb.color}"></span>${esc(kb.name)}</span>` : '—'}</td>
    <td><span class="type-pill">${esc(doc.type)}</span></td>
    <td class="mono muted">${esc(doc.version)}</td>
    <td>${renderDocStatus(doc.status)}</td>
    <td><span class="user-cell"><span class="avatar xs" style="background:${owner?.color || '#667085'}">${owner?.initials || '?'}</span>${esc(owner?.name || '—')}</span></td>
    <td class="muted nowrap">${esc(doc.updatedAt)}</td>
    <td><div class="row-actions">${docActionsFor(doc).join('')}</div></td>
  </tr>`;
}

function renderDocCard(doc) {
  const kb = getKbById(doc.kbId);
  const owner = getUserById(doc.owner);
  return `<article class="doc-card card">
    <button class="doc-card-main" data-action="open-doc" data-id="${doc.id}">
      <span class="file-icon ${doc.type.toLowerCase()}">${icon('file', 18)}</span>
      <span class="doc-card-title"><strong>${esc(doc.title)}</strong><span>${esc(doc.type)} · ${esc(doc.size)}${doc.pages ? ` · ${doc.pages} 页` : ''}</span></span>
      ${renderDocStatus(doc.status)}
    </button>
    <div class="doc-card-meta">
      ${kb ? `<span class="kb-chip sm"><span class="dot" style="background:${kb.color}"></span>${esc(kb.name)}</span>` : '<span class="muted">—</span>'}
      <span class="mono">${esc(doc.version)}</span>
      <span>${esc(owner?.name || '—')} · ${esc(doc.updatedAt)}</span>
    </div>
    <div class="doc-card-actions">
      <button class="link-btn" data-action="open-doc" data-id="${doc.id}">${icon('eye', 14)} 查看详情</button>
      <div class="row-actions">${docActionsFor(doc).join('')}</div>
    </div>
  </article>`;
}

function renderDocStatus(status) {
  const meta = docStatusMeta(status);
  return `<span class="status-badge ${meta.className}">${status === 'parsing' ? '<span class="spinner"></span>' : '<span class="dot"></span>'}${meta.label}</span>`;
}

function iconAction(op, iconName, title, action, id, extra = '') {
  const opAttr = action === 'doc-action' ? `data-op="${op}"` : '';
  return `<button class="icon-btn ${extra}" data-action="${action}" data-id="${id}" ${opAttr} title="${title}">${icon(iconName, 16)}</button>`;
}

/* ------------------------------
   10. 工单
   ------------------------------ */

function renderTickets() {
  const all = visibleTickets();
  const filter = state.ticketFilter;
  const counts = {
    all: all.length,
    pending: all.filter((t) => t.status === 'pending').length,
    replied: all.filter((t) => t.status === 'replied').length,
    closed: all.filter((t) => t.status === 'closed').length,
    cancelled: all.filter((t) => t.status === 'cancelled').length,
  };
  const labels = {
    all: '全部',
    pending: '待处理',
    replied: '已回复',
    closed: '已关闭',
    cancelled: '已取消',
  };
  const filtered = all.filter((t) => (
    (filter.status === 'all' || t.status === filter.status)
    && (!filter.q || `${t.id} ${t.subject} ${t.question || ''}`.toLowerCase().includes(filter.q.toLowerCase()))
  ));

  return `<div class="page-stack">
    <div class="page-head">
      <div><h2>工单列表</h2><p>${canViewAllTickets() ? 'AI 无法可靠回答时自动建单；用户也可以随时手动转人工。' : '查看工单状态与客服回复；未关闭或未取消前可以补充说明，也可以自行取消工单。'}</p></div>
      <div class="page-actions"><button class="btn btn-primary" data-action="open-create-ticket">${icon('plus', 16)} 新建工单</button></div>
    </div>
    <div class="summary-line">共 ${all.length} 个工单 · <strong>${counts.pending}</strong> 待处理 · <strong>${counts.replied}</strong> 已回复 · <strong>${counts.closed}</strong> 已关闭 · <strong>${counts.cancelled}</strong> 已取消</div>
    <div class="toolbar card">
      <div class="tabs">
        ${['all', 'pending', 'replied', 'closed', 'cancelled'].map((s) => `<button class="tab ${filter.status === s ? 'active' : ''}" data-action="filter-ticket-status" data-status="${s}">${labels[s]} <span>${counts[s]}</span></button>`).join('')}
      </div>
      <div class="toolbar-right">
        <div class="search-box">${icon('search', 16)}<input id="ticket-search" data-filter="ticket-search" placeholder="搜索工单号或问题…" value="${esc(filter.q)}"></div>
        ${canViewAllTickets()
          ? `<select id="ticket-kb" data-filter="ticket-kb" class="select-sm">
              <option value="all">全部知识库</option>
              ${accessibleKbs().map((kb) => `<option value="${kb.id}" ${filter.kb === kb.id ? 'selected' : ''}>${esc(kb.name)}</option>`).join('')}
            </select>`
          : ''}
        ${canViewAllTickets()
          ? `<select id="ticket-source" data-filter="ticket-source" class="select-sm">
              <option value="all" ${filter.source === 'all' ? 'selected' : ''}>全部来源</option>
              <option value="auto" ${filter.source === 'auto' ? 'selected' : ''}>自动建单</option>
              <option value="manual" ${filter.source === 'manual' ? 'selected' : ''}>手动建单</option>
            </select>
            <select id="ticket-creator" data-filter="ticket-creator" class="select-sm">
              <option value="all" ${filter.creator === 'all' ? 'selected' : ''}>全部创建人</option>
              ${state.users.map((u) => `<option value="${u.id}" ${filter.creator === u.id ? 'selected' : ''}>${esc(u.name)}</option>`).join('')}
            </select>`
          : ''}
        <select id="ticket-sort" data-filter="ticket-sort" class="select-sm">
          <option value="updated" ${filter.sort === 'updated' ? 'selected' : ''}>最近更新</option>
          <option value="created" ${filter.sort === 'created' ? 'selected' : ''}>最新创建</option>
        </select>
      </div>
    </div>
    <div class="ticket-list">
      ${filtered.length
        ? filtered.map(renderTicketRow).join('')
        : `<div class="empty-state card">${icon('inbox', 28)}<h3>没有匹配的工单</h3><p>${canViewAllTickets() ? '当前筛选条件下没有工单。' : '你还没有创建工单，可以在问答页点击“转人工”。'}</p></div>`}
    </div>
  </div>`;
}

function renderTicketRow(t) {
  const st = ticketStatusMeta(t.status);
  const unread = t.unreadFor.includes(state.user.id);
  const creator = getUserById(t.creator);
  const visibleMessages = t.messages.filter((m) => canViewAllTickets() || !m.internal);
  const nonSystem = visibleMessages.filter((m) => m.sender !== 'system');
  const lastMessage = nonSystem[nonSystem.length - 1];
  const showPreview = nonSystem.length > 1 && lastMessage;
  const author = getUserById(lastMessage?.sender)?.name || '';
  const preview = showPreview ? `${author}：${shorten(lastMessage.text, 42)}` : '';
  return `<button class="ticket-row" data-action="open-ticket" data-id="${t.id}">
    <span class="ticket-row-icon ${st.className}">${icon('ticket', 18)}</span>
    <span class="ticket-row-main">
      <span class="ticket-subject">${esc(t.subject)} ${unread ? '<span class="unread-dot" title="有未读更新"></span>' : ''}</span>
      ${preview ? `<span class="ticket-preview">${esc(preview)}</span>` : ''}
      <span class="ticket-meta"><span class="mono">${t.id}</span><span class="source-pill ${t.source}">${t.source === 'auto' ? '自动建单' : '手动建单'}</span>${canViewAllTickets() ? `<span>${esc(creator?.name || '—')}</span>` : ''}<span>${esc(t.updatedAt)}</span></span>
    </span>
    <span class="ticket-row-side"><span class="status-badge ${st.className}"><span class="dot"></span>${st.label}</span>${icon('chevronRight', 17)}</span>
  </button>`;
}

/* ------------------------------
   11. 历史记录
   ------------------------------ */

function historyTypeMeta(h) {
  if (h.type === 'answer') return { label: '有据回答', className: 'badge-success' };
  if (h.type === 'weak') return { label: '证据不足', className: 'badge-warning' };
  if (h.type === 'refusal:no-evidence') {
    return h.ticketId
      ? { label: '已转人工', className: 'badge-danger' }
      : { label: '无法回答', className: 'badge-danger' };
  }
  if (h.type === 'refusal:out') return { label: '范围外拒答', className: 'badge-neutral' };
  return { label: '问答记录', className: 'badge-neutral' };
}

function dateOffset(days) {
  const date = new Date();
  date.setDate(date.getDate() - days);
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

function historyPresetActive(filter, key) {
  const today = dateOffset(0);
  if (key === 'all') return !filter.from && !filter.to;
  if (key === 'today') return filter.from === today && filter.to === today;
  const days = key === '7' ? 7 : 30;
  return filter.from === dateOffset(days - 1) && filter.to === today;
}

function renderHistory() {
  const filter = state.historyFilter;
  const global = isGlobalAdmin();
  const scope = global ? (filter.scope || 'mine') : 'mine';
  const base = scope === 'all'
    ? state.history
    : state.history.filter((h) => h.userId === state.user.id);
  const all = base
    .filter((h) => scope !== 'all' || filter.userId === 'all' || h.userId === filter.userId)
    .sort((a, b) => b.createdAt.localeCompare(a.createdAt));
  const q = filter.q.trim().toLowerCase();
  const filtered = all.filter((h) => {
    const date = (h.createdAt || '').slice(0, 10);
    if (filter.from && date < filter.from) return false;
    if (filter.to && date > filter.to) return false;
    if (!q) return true;
    return [h.question, h.clarification, h.contextQuestion]
      .filter(Boolean)
      .join(' ')
      .toLowerCase()
      .includes(q);
  });
  const answered = all.filter((h) => h.type === 'answer' || h.type === 'weak').length;
  const escalated = all.filter((h) => h.type === 'refusal:no-evidence' || h.type === 'refusal:out').length;
  const preset = (key, label) => `<button class="filter-chip ${historyPresetActive(filter, key) ? 'active' : ''}" data-action="history-preset" data-days="${key}">${label}</button>`;

  return `<div class="page-stack">
    <div class="page-head">
      <div><h2>问答历史</h2><p>${isGlobalAdmin() ? '按时间和问题内容回看问答记录；可切换“我的 / 全部用户”，全部视图只读。' : '按时间和问题内容回看你的问答记录；历史保存在浏览器本地。'}</p></div>
      <div class="page-actions"><button class="btn btn-danger-ghost btn-sm" data-action="clear-history" ${all.length ? '' : 'disabled'}>${icon('trash', 15)} 清空我的历史</button></div>
    </div>
    <div class="summary-line">共 ${all.length} 条记录 · <strong>${answered}</strong> 有据回答 · <strong>${escalated}</strong> 拒答/转人工${scope === 'all' ? ' · 全局管理员视图' : ''}</div>
    <div class="toolbar card">
      <div class="history-filters">
        ${global ? `<div class="history-scope">
          <button class="filter-chip ${scope === 'mine' ? 'active' : ''}" data-action="history-scope" data-scope="mine">我的</button>
          <button class="filter-chip ${scope === 'all' ? 'active' : ''}" data-action="history-scope" data-scope="all">全部用户</button>
          ${scope === 'all' ? `<select id="history-user" data-filter="history-user" class="select-sm"><option value="all">不限用户</option>${state.users.map((u) => `<option value="${u.id}" ${filter.userId === u.id ? 'selected' : ''}>${esc(u.name)}</option>`).join('')}</select>` : ''}
        </div>` : ''}
        <div class="search-box">${icon('search', 16)}<input id="history-search" data-filter="history-search" placeholder="搜索问题内容…" value="${esc(filter.q)}"></div>
        <div class="history-presets">
          ${preset('today', '今天')}
          ${preset('7', '近7天')}
          ${preset('30', '近30天')}
          ${preset('all', '全部')}
        </div>
        <div class="date-range">
          <input id="history-from" class="select-sm date-input" type="date" data-filter="history-from" value="${esc(filter.from)}" title="开始日期" aria-label="开始日期">
          <span>至</span>
          <input id="history-to" class="select-sm date-input" type="date" data-filter="history-to" value="${esc(filter.to)}" title="结束日期" aria-label="结束日期">
        </div>
        <button class="btn btn-ghost btn-sm" data-action="reset-history-filter">清空筛选</button>
      </div>
    </div>
    <div class="table-card card history-table"><div class="table-scroll"><table>
      <thead><tr><th>时间</th>${scope === 'all' ? '<th>用户</th>' : ''}<th>问题</th><th>结果</th><th>知识库</th><th>反馈</th><th></th></tr></thead>
      <tbody>${filtered.length
        ? filtered.map((h) => renderHistoryRow(h, scope === 'all')).join('')
        : `<tr><td colspan="${scope === 'all' ? 7 : 6}"><div class="empty-row">${icon('search', 20)} 没有匹配的历史记录</div></td></tr>`}</tbody>
    </table></div></div>
    <div class="history-cards">
      ${filtered.length
        ? filtered.map((h) => renderHistoryCard(h, scope === 'all')).join('')
        : `<div class="empty-state card">${icon('search', 28)}<h3>没有匹配的历史记录</h3><p>换个关键词或日期范围试试。</p></div>`}
    </div>
  </div>`;
}

function renderHistoryRow(h, showUser = false) {
  const meta = historyTypeMeta(h);
  const user = getUserById(h.userId);
  return `<tr>
    <td class="muted nowrap">${esc(h.createdAt)}</td>
    ${showUser ? `<td><span class="user-cell"><span class="avatar xs" style="background:${user?.color || '#667085'}">${user?.initials || '?'}</span>${esc(user?.name || '—')}</span></td>` : ''}
    <td><div class="history-question-wrap"><button class="link-btn history-question" data-action="open-history" data-id="${h.id}">${esc(h.question)}</button>${h.contextQuestion ? '<span class="mini-badge">追问</span>' : ''}</div>${h.clarification ? `<span class="history-clarification">补充：${esc(h.clarification)}</span>` : ''}</td>
    <td><span class="badge ${meta.className}">${meta.label}</span></td>
    <td>${h.kbNames?.length ? h.kbNames.map((name) => `<span class="kb-chip sm">${esc(name)}</span>`).join(' ') : '—'}</td>
    <td>${h.feedback ? `<span class="feedback-pill ${h.feedback}">${h.feedback === 'up' ? icon('thumbUp', 14) : icon('thumbDown', 14)} ${h.feedback === 'up' ? '有帮助' : '没帮助'}</span>` : '<span class="muted">—</span>'}</td>
    <td><div class="row-actions"><button class="icon-btn" data-action="open-history" data-id="${h.id}" title="查看详情">${icon('eye', 16)}</button>${isGlobalAdmin() && state.historyFilter.scope === 'all' && h.userId !== state.user.id ? '' : `<button class="icon-btn danger" data-action="delete-history" data-id="${h.id}" title="删除记录">${icon('trash', 16)}</button>`}</div></td>
  </tr>`;
}

function renderHistoryCard(h, showUser = false) {
  const meta = historyTypeMeta(h);
  const user = getUserById(h.userId);
  return `<button class="history-card card" data-action="open-history" data-id="${h.id}">
    <span class="history-card-top"><span class="badge ${meta.className}">${meta.label}</span><span class="muted">${showUser ? `${esc(user?.name || '—')} · ` : ''}${esc(h.createdAt)}</span></span>
    <span class="history-card-question">${esc(h.question)} ${h.contextQuestion ? '<span class="mini-badge">追问</span>' : ''}</span>
    ${h.clarification ? `<span class="history-clarification">补充：${esc(h.clarification)}</span>` : ''}
    <span class="history-card-meta">${h.kbNames?.length ? h.kbNames.map((name) => `<span class="kb-chip sm">${esc(name)}</span>`).join(' ') : '<span class="muted">—</span>'}${h.feedback ? `<span class="feedback-pill ${h.feedback}">${h.feedback === 'up' ? icon('thumbUp', 14) : icon('thumbDown', 14)} ${h.feedback === 'up' ? '有帮助' : '没帮助'}</span>` : ''}</span>
  </button>`;
}

/* ------------------------------
   11.5 账号与角色（全局管理员）
   ------------------------------ */

const ACCOUNT_ROLE_OPTIONS = [
  { id: 'user', label: '普通用户', desc: '提问、搜索、查看自己的工单与历史' },
  { id: 'admin', label: '知识库管理员', desc: '管理被授权的知识库、文档与成员' },
  { id: 'agent', label: '客服人员', desc: '回复、关闭工单，查看反馈' },
  { id: 'global_admin', label: '全局管理员', desc: '账号/角色、全部知识库、全局查看' },
];

function renderAccounts() {
  const filter = state.accountFilter;
  const q = filter.q.trim().toLowerCase();
  const users = state.users
    .filter((u) => !q || `${u.name} ${u.email} ${u.roleLabel}`.toLowerCase().includes(q))
    .slice()
    .sort((a, b) => a.name.localeCompare(b.name, 'zh-Hans-CN'));
  const count = (role) => state.users.filter((u) => u.roles.includes(role)).length;
  return `<div class="page-stack">
    <div class="page-head">
      <div><h2>账号与角色</h2><p>全局管理员创建账号、分配全局角色；知识库成员在知识库页维护。</p></div>
      <div class="page-actions"><button class="btn btn-primary" data-action="open-account-create">${icon('plus', 16)} 新建账号</button></div>
    </div>
    <div class="summary-line">共 ${state.users.length} 个账号 · <strong>${count('global_admin')}</strong> 全局管理员 · <strong>${count('admin')}</strong> 知识库管理员 · <strong>${count('agent')}</strong> 客服</div>
    <div class="toolbar card">
      <div class="search-box">${icon('search', 16)}<input id="account-search" data-filter="account-search" placeholder="搜索姓名、邮箱或角色…" value="${esc(filter.q)}"></div>
      <div class="toolbar-right"><span class="muted" style="font-size:10.5px">${icon('lock', 13)} 演示环境不校验密码</span></div>
    </div>
    <div class="table-card card accounts-table">
      <div class="table-scroll"><table>
        <thead><tr><th>账号</th><th>登录邮箱</th><th>全局角色</th><th>知识库成员关系</th><th class="right">操作</th></tr></thead>
        <tbody>${users.length
          ? users.map((u) => {
            const kbs = state.kbs.filter((kb) => kb.members.includes(u.id));
            return `<tr>
              <td><span class="user-cell"><span class="avatar xs" style="background:${u.color}">${u.initials}</span><div><strong>${esc(u.name)}</strong><small class="muted">${esc(u.title || '—')}</small></div></span></td>
              <td class="mono muted">${esc(u.email)}</td>
              <td><div class="role-pills">${u.roles.map((r) => `<span class="role-pill ${r}">${esc(roleLabelForRoles([r]))}</span>`).join('')}</div></td>
              <td>${u.roles.includes('global_admin') ? '<span class="mini-badge">全部知识库（全局权限）</span>' : (kbs.length ? kbs.map((kb) => `<span class="kb-chip sm"><span class="dot" style="background:${kb.color}"></span>${esc(kb.name)}</span>`).join(' ') : '<span class="muted">未加入知识库</span>')}</td>
              <td><div class="row-actions">${u.id === state.user.id
                ? `<span class="mini-badge">当前账号</span>`
                : `<button class="btn btn-ghost btn-sm" data-action="open-account-edit" data-user="${u.id}">编辑角色</button>`}</div></td>
            </tr>`;
          }).join('')
          : `<tr><td colspan="5"><div class="empty-row">${icon('search', 20)} 没有匹配的账号</div></td></tr>`}</tbody>
      </table></div>
    </div>
    <div class="accounts-cards">
      ${users.length
        ? users.map((u) => {
          const kbs = state.kbs.filter((kb) => kb.members.includes(u.id));
          return `<article class="account-manage-card card">
            <div class="account-manage-head">
              <span class="avatar sm" style="background:${u.color}">${u.initials}</span>
              <div><strong>${esc(u.name)}</strong><span>${esc(u.email)}</span></div>
              ${u.id === state.user.id ? '<span class="mini-badge">当前账号</span>' : `<button class="link-btn" data-action="open-account-edit" data-user="${u.id}">编辑角色</button>`}
            </div>
            <div class="role-pills">${u.roles.map((r) => `<span class="role-pill ${r}">${esc(roleLabelForRoles([r]))}</span>`).join('')}</div>
            <div class="account-manage-meta">${u.roles.includes('global_admin') ? '<span class="mini-badge">全部知识库（全局权限）</span>' : (kbs.length ? kbs.map((kb) => `<span class="kb-chip sm">${esc(kb.name)}</span>`).join(' ') : '<span class="muted">未加入知识库</span>')}</div>
          </article>`;
        }).join('')
        : `<div class="empty-state card">${icon('search', 24)}<h3>没有匹配的账号</h3><p>换个关键词试试。</p></div>`}
    </div>
  </div>`;
}

/* ------------------------------
   12. 知识库
   ------------------------------ */

function deleteKb(kbId) {
  const kb = state.kbs.find((item) => item.id === kbId);
  if (!kb || !canDeleteKb(kb)) return;
  const docs = state.docs.filter((doc) => doc.kbId === kbId);
  state.kbs = state.kbs.filter((item) => item.id !== kbId);
  state.docs = state.docs.filter((doc) => doc.kbId !== kbId);
  state.recycleBin.unshift({
    id: uid('recycle'),
    kb: clone(kb),
    docs: clone(docs),
    deletedAt: nowStr(),
    deletedBy: state.user.id,
    purgeAt: Date.now() + 30 * 86400000,
  });
  state.answerCache.clear();
  if (state.docsFilter.kb === kbId) state.docsFilter.kb = 'all';
  state.kbTab = 'recycle';
  state.modal = null;
  render();
  showToast(`《${kb.name}》已移入回收站，30 天内可恢复`, 'info');
}

function restoreKb(recycleId) {
  const item = state.recycleBin.find((entry) => entry.id === recycleId);
  if (!item) return;
  if (!isGlobalAdmin() && !item.kb.admins.includes(state.user.id)) {
    showToast('无权恢复该知识库', 'error');
    return;
  }
  if (state.kbs.some((kb) => kb.id === item.kb.id)) {
    showToast('同名知识库已存在，无法恢复', 'warning');
    return;
  }
  state.kbs.unshift(clone(item.kb));
  const existingIds = new Set(state.docs.map((doc) => doc.id));
  item.docs.forEach((doc) => {
    if (!existingIds.has(doc.id)) state.docs.push(clone(doc));
  });
  state.recycleBin = state.recycleBin.filter((entry) => entry.id !== recycleId);
  state.answerCache.clear();
  state.kbTab = 'active';
  render();
  showToast(`《${item.kb.name}》已恢复`);
}

function canDeleteKb(kb) {
  if (!kb) return false;
  return isGlobalAdmin() || (isAdmin() && kb.admins.includes(state.user.id));
}

function recycleItemForKb(kbId) {
  return state.recycleBin.find((item) => item.kb.id === kbId) || null;
}

function formatPurgeDate(ms) {
  const date = new Date(ms);
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

function daysUntil(ms) {
  return Math.max(0, Math.ceil((ms - Date.now()) / 86400000));
}

function renderKbs() {
  state.recycleBin = state.recycleBin.filter((item) => item.purgeAt > Date.now());
  const kbs = adminKbs();
  const deleted = state.recycleBin.filter((item) => isGlobalAdmin() || item.kb.admins.includes(state.user.id));
  const tab = state.kbTab === 'recycle' ? 'recycle' : 'active';
  return `<div class="page-stack">
    <div class="page-head">
      <div><h2>${tab === 'recycle' ? '知识库回收站' : '知识库列表'}</h2><p>${tab === 'recycle' ? '删除的知识库保留 30 天；到期后自动永久删除。' : '知识库是权限的最小单位。成员关系决定检索范围，角色决定能做什么。'}</p></div>
      <div class="page-actions">${tab === 'active'
        ? `<button class="btn btn-primary" data-action="open-create-kb">${icon('plus', 16)} 新建知识库</button>`
        : `<button class="btn btn-secondary" data-action="kb-tab" data-tab="active">${icon('arrowLeft', 16)} 返回知识库</button>`}</div>
    </div>
    <div class="kb-tabs">
      <button class="kb-tab ${tab === 'active' ? 'active' : ''}" data-action="kb-tab" data-tab="active">${icon('layers', 15)} 知识库 <span>${kbs.length}</span></button>
      <button class="kb-tab ${tab === 'recycle' ? 'active' : ''}" data-action="kb-tab" data-tab="recycle">${icon('trash', 15)} 回收站 <span>${deleted.length}</span></button>
    </div>
    ${tab === 'active'
      ? `<div class="summary-line">你管理 ${kbs.length} 个知识库 · 成员与文档范围可独立维护</div>
        <div class="kb-grid">
          ${kbs.length ? kbs.map(renderKbCard).join('') : `<div class="empty-state card">${icon('layers', 28)}<h3>还没有知识库</h3><p>创建知识库后，上传文档并邀请成员。</p></div>`}
        </div>`
      : `<div class="summary-line">回收站 ${deleted.length} 个知识库 · 保留 30 天 · 全局管理员与原知识库管理员可恢复</div>
        <div class="recycle-list">
          ${deleted.length ? deleted.map(renderRecycleItem).join('') : `<div class="empty-state card">${icon('trash', 28)}<h3>回收站为空</h3><p>删除的知识库会在这里保留 30 天。</p></div>`}
        </div>`}
  </div>`;
}

function renderRecycleItem(item) {
  const canRestore = isGlobalAdmin() || item.kb.admins.includes(state.user.id);
  const remaining = daysUntil(item.purgeAt);
  const deleter = getUserById(item.deletedBy);
  return `<article class="recycle-card card">
    <span class="recycle-icon">${icon('layers', 20)}</span>
    <div class="recycle-main">
      <div class="recycle-title"><h3>${esc(item.kb.name)}</h3><span class="mini-badge mini-danger">回收中</span></div>
      <p>${esc(item.kb.description)}</p>
      <div class="recycle-meta">
        <span>删除人 ${esc(deleter?.name || '—')}</span>
        <span>删除时间 ${esc(item.deletedAt)}</span>
        <span>${item.docs.length} 份文档</span>
        <span class="recycle-days">${remaining} 天后永久删除</span>
      </div>
    </div>
    <div class="recycle-actions">
      <span class="muted">${formatPurgeDate(item.purgeAt)} 到期</span>
      <button class="btn btn-secondary btn-sm" data-action="restore-kb" data-id="${item.id}" ${canRestore ? '' : 'disabled'}>${icon('reset', 15)} 恢复知识库</button>
    </div>
  </article>`;
}

function renderKbCard(kb) {
  const docs = state.docs.filter((d) => d.kbId === kb.id);
  const members = kb.members.map((id) => getUserById(id)).filter(Boolean);
  return `<div class="kb-card card">
    <div class="kb-card-head"><span class="kb-icon" style="background:${kb.color}1a;color:${kb.color}">${icon(kb.icon || 'book', 20)}</span><span class="mini-badge">${members.length} 位成员</span></div>
    <h3>${esc(kb.name)}</h3>
    <p>${esc(kb.description)}</p>
    <div class="kb-stats"><span><strong>${docs.length}</strong> 份文档</span><span><strong>${docs.filter((d) => d.status === 'success').length}</strong> 已就绪</span><span><strong>${kb.admins.length}</strong> 管理员</span></div>
    <div class="avatar-stack">${members.map((u) => `<span class="avatar xs" style="background:${u.color}" title="${esc(u.name)} · ${esc(u.roleLabel)}">${u.initials}</span>`).join('')}</div>
    <div class="kb-actions"><button class="btn btn-secondary btn-sm" data-action="open-kb-members" data-kb="${kb.id}">${icon('user', 15)} 管理成员</button><button class="btn btn-ghost btn-sm" data-action="view-kb-docs" data-kb="${kb.id}">查看文档 ${icon('arrowUpRight', 14)}</button>${canDeleteKb(kb) ? `<button class="icon-btn danger" data-action="open-delete-kb" data-kb="${kb.id}" title="删除知识库">${icon('trash', 16)}</button>` : ''}</div>
  </div>`;
}

/* ------------------------------
   12. 反馈
   ------------------------------ */

function renderFeedback() {
  const all = [...state.feedbacks].sort((a, b) => b.createdAt.localeCompare(a.createdAt));
  const filter = state.feedbackFilter;
  const reasons = [...new Set(all.map((f) => f.reason).filter(Boolean))].sort();
  const filtered = all.filter((f) => {
    const date = (f.createdAt || '').slice(0, 10);
    if (filter.from && date < filter.from) return false;
    if (filter.to && date > filter.to) return false;
    if (filter.type !== 'all' && f.type !== filter.type) return false;
    if (filter.answerType !== 'all' && (f.answerType || 'answer') !== filter.answerType) return false;
    if (filter.reason !== 'all' && f.reason !== filter.reason) return false;
    if (filter.q && !`${f.question || ''} ${f.reason || ''} ${f.answer || ''}`.toLowerCase().includes(filter.q.toLowerCase())) return false;
    return true;
  });
  const ups = all.filter((f) => f.type === 'up').length;
  const downs = all.filter((f) => f.type === 'down').length;
  const reasonCounts = {};
  all.filter((f) => f.type === 'down' && f.reason).forEach((f) => {
    const key = f.reason.split('：')[0];
    reasonCounts[key] = (reasonCounts[key] || 0) + 1;
  });
  const topReason = Object.entries(reasonCounts).sort((a, b) => b[1] - a[1])[0]?.[0] || '暂无';

  return `<div class="page-stack">
    <div class="page-head"><div><h2>反馈记录</h2><p>按时间查看用户评价与原因分布。</p></div></div>
    <div class="summary-line">共 ${all.length} 条反馈 · <strong>${ups}</strong> 有帮助 · <strong>${downs}</strong> 没帮助 · 主要原因：<strong>${esc(topReason)}</strong></div>
    <div class="toolbar card feedback-toolbar">
      <div class="tabs">
        <button class="tab ${filter.type === 'all' ? 'active' : ''}" data-action="filter-feedback-type" data-type="all">全部 <span>${all.length}</span></button>
        <button class="tab ${filter.type === 'up' ? 'active' : ''}" data-action="filter-feedback-type" data-type="up">有帮助 <span>${ups}</span></button>
        <button class="tab ${filter.type === 'down' ? 'active' : ''}" data-action="filter-feedback-type" data-type="down">没帮助 <span>${downs}</span></button>
      </div>
      <div class="toolbar-right feedback-filters">
        <div class="search-box">${icon('search', 16)}<input id="feedback-search" data-filter="feedback-search" placeholder="搜索回答、问题或原因…" value="${esc(filter.q)}"></div>
        <select id="feedback-answer-type" data-filter="feedback-answer-type" class="select-sm">
          <option value="all" ${filter.answerType === 'all' ? 'selected' : ''}>全部回答类型</option>
          <option value="answer" ${filter.answerType === 'answer' ? 'selected' : ''}>有据回答</option>
          <option value="weak" ${filter.answerType === 'weak' ? 'selected' : ''}>证据不足</option>
          <option value="refusal" ${filter.answerType === 'refusal' ? 'selected' : ''}>拒答</option>
        </select>
        <select id="feedback-reason" data-filter="feedback-reason" class="select-sm">
          <option value="all" ${filter.reason === 'all' ? 'selected' : ''}>全部原因</option>
          ${reasons.map((reason) => `<option value="${esc(reason)}" ${filter.reason === reason ? 'selected' : ''}>${esc(reason)}</option>`).join('')}
        </select>
        <input id="feedback-from" class="select-sm date-input" type="date" data-filter="feedback-from" value="${esc(filter.from)}" title="开始日期" aria-label="开始日期">
        <span class="date-sep">至</span>
        <input id="feedback-to" class="select-sm date-input" type="date" data-filter="feedback-to" value="${esc(filter.to)}" title="结束日期" aria-label="结束日期">
        <button class="btn btn-ghost btn-sm" data-action="reset-feedback-filter">清空筛选</button>
      </div>
    </div>
    <div class="table-card card feedback-table"><div class="table-scroll"><table>
      <thead><tr><th>时间</th><th>用户</th><th>评价</th><th>原因</th><th>问题</th><th>知识库</th><th></th></tr></thead>
      <tbody>${filtered.length
        ? filtered.map(renderFeedbackRow).join('')
        : `<tr><td colspan="7"><div class="empty-row">${icon('search', 20)} 没有匹配的反馈</div></td></tr>`}</tbody>
    </table></div></div>
    <div class="feedback-cards">
      ${filtered.length
        ? filtered.map(renderFeedbackCard).join('')
        : `<div class="empty-state card">${icon('search', 26)}<h3>没有匹配的反馈</h3><p>换个评价类型或关键词试试。</p></div>`}
    </div>
  </div>`;
}

function renderFeedbackRow(f) {
  const u = getUserById(f.userId);
  return `<tr>
    <td class="muted nowrap">${esc(f.createdAt)}</td>
    <td><span class="user-cell"><span class="avatar xs" style="background:${u?.color || '#667085'}">${u?.initials || '?'}</span>${esc(u?.name || '—')}</span></td>
    <td><span class="feedback-pill ${f.type}">${f.type === 'up' ? icon('thumbUp', 14) : icon('thumbDown', 14)} ${f.type === 'up' ? '有帮助' : '没帮助'}</span></td>
    <td>${f.reason ? `<span class="mini-badge">${esc(f.reason)}</span>` : '<span class="muted">—</span>'}</td>
    <td><button class="link-btn" data-action="open-feedback" data-id="${f.id}">${esc(f.question)}</button></td>
    <td>${f.kbName ? `<span class="kb-chip sm">${esc(f.kbName)}</span>` : '—'}</td>
    <td><button class="icon-btn" data-action="open-feedback" data-id="${f.id}" title="查看">${icon('eye', 16)}</button></td>
  </tr>`;
}

function renderFeedbackCard(f) {
  const u = getUserById(f.userId);
  return `<button class="feedback-card card" data-action="open-feedback" data-id="${f.id}">
    <span class="feedback-card-top">
      <span class="feedback-pill ${f.type}">${f.type === 'up' ? icon('thumbUp', 13) : icon('thumbDown', 13)} ${f.type === 'up' ? '有帮助' : '没帮助'}</span>
      <span class="muted">${esc(f.createdAt)}</span>
    </span>
    <span class="feedback-card-question">${esc(f.question || '（未记录问题）')}</span>
    <span class="feedback-card-meta">
      <span class="user-cell"><span class="avatar xs" style="background:${u?.color || '#667085'}">${u?.initials || '?'}</span>${esc(u?.name || '—')}</span>
      ${f.kbName ? `<span class="kb-chip sm">${esc(f.kbName)}</span>` : ''}
      ${f.reason ? `<span class="mini-badge">${esc(f.reason)}</span>` : ''}
    </span>
  </button>`;
}

/* ------------------------------
   13. 弹窗
   ------------------------------ */

function renderModal() {
  if (!state.modal) return '';
  const m = state.modal;
  if (m.type === 'search') return renderSearchModal(m);
  if (m.type === 'canned-replies') return renderCannedRepliesModal(m);
  if (m.type === 'create-ticket') return renderCreateTicketModal(m);
  if (m.type === 'feedback-reason') return renderFeedbackReasonModal(m);
  if (m.type === 'confirm-delete-doc') {
    return renderConfirmModal(
      '删除文档',
      `确定删除《${m.docTitle}》吗？历史回答与工单中的引用会保留快照，但后续检索不再使用该文档。`,
      '删除',
      'confirm-delete-doc',
      m.docId,
      'btn-danger',
    );
  }
  if (m.type === 'confirm-close-ticket') {
    return renderConfirmModal(
      '关闭工单',
      `确定关闭工单 ${m.ticketId} 吗？关闭后用户不能再补充，历史消息会保留。`,
      '关闭工单',
      'confirm-close-ticket',
      m.ticketId,
      'btn-danger',
    );
  }
  if (m.type === 'confirm-cancel-ticket') {
    return renderConfirmModal(
      '取消工单',
      `确定取消工单 ${m.ticketId} 吗？取消后客服将不再处理，历史消息会保留。`,
      '取消工单',
      'confirm-cancel-ticket',
      m.ticketId,
      'btn-danger',
    );
  }
  if (m.type === 'confirm-delete-history') {
    return renderConfirmModal(
      '删除历史记录',
      '确定删除这条问答记录吗？删除后不可恢复。',
      '删除',
      'confirm-delete-history',
      m.id,
      'btn-danger',
    );
  }
  if (m.type === 'confirm-reset-demo') {
    return renderConfirmModal(
      '重置演示数据',
      '确定重置全部演示数据吗？文档、工单、反馈与问答历史会恢复初始状态；个性化设置会保留。',
      '重置数据',
      'confirm-reset-demo',
      '',
      'btn-danger',
    );
  }
  if (m.type === 'confirm-clear-history') {
    return renderConfirmModal(
      '清空我的历史记录',
      '确定清空当前账号的全部问答历史吗？删除后不可恢复，可通过“重置演示数据”恢复种子记录。',
      '清空',
      'confirm-clear-history',
      '',
      'btn-danger',
    );
  }
  if (m.type === 'replace-doc') return renderReplaceDocModal(m);
  if (m.type === 'create-kb') return renderCreateKbModal();
  if (m.type === 'kb-members') return renderKbMembersModal(m);
  if (m.type === 'account-create') return renderAccountModal({});
  if (m.type === 'transfer-doc') {
    const doc = state.docs.find((d) => d.id === m.docId);
    const body = `<form class="form-stack" data-form="transfer-doc" data-id="${m.docId}">
      <div class="info-card">${icon('user', 18)}<div><strong>转交《${esc(doc?.title || '')}》负责人</strong><p>当前负责人：${esc(getUserById(doc?.owner)?.name || '—')}。转交不影响历史引用快照中的原负责人。</p></div></div>
      <div class="field"><label for="doc-owner">新负责人</label><select id="doc-owner" name="owner" required>${state.users.map((u) => `<option value="${u.id}" ${u.id === doc?.owner ? 'selected' : ''}>${esc(u.name)} · ${esc(u.roleLabel)}</option>`).join('')}</select></div>
      <div class="modal-actions"><button type="button" class="btn btn-secondary" data-action="close-modal">取消</button><button type="submit" class="btn btn-primary">${icon('check', 16)} 保存负责人</button></div>
    </form>`;
    return modalShell('转交文档负责人', body, { subtitle: '仅知识库管理员/全局管理员可操作' });
  }
  if (m.type === 'delete-kb') {
    const kb = getKbById(m.kbId);
    const body = `<form class="form-stack" data-form="delete-kb" data-id="${m.kbId}">
      <div class="danger-callout">${icon('alert', 18)}<div><strong>删除后立即不可检索</strong><p>知识库会进入回收站 30 天；全局管理员与原知识库管理员可恢复。历史回答和工单引用快照会保留。</p></div></div>
      <div class="field"><label for="delete-kb-name">输入知识库名称确认：<span class="mono">${esc(kb?.name || '')}</span></label><input id="delete-kb-name" name="confirmName" autocomplete="off" required placeholder="请输入完整名称"></div>
      <div class="modal-actions"><button type="button" class="btn btn-secondary" data-action="close-modal">取消</button><button type="submit" class="btn btn-danger">${icon('trash', 16)} 删除并放入回收站</button></div>
    </form>`;
    return modalShell('删除知识库', body, { subtitle: '软删除 · 30 天可恢复' });
  }
  if (m.type === 'account-edit') return renderAccountModal(m);
  if (m.type === 'history-detail') return renderHistoryDetailModal(m);
  if (m.type === 'feedback-detail') return renderFeedbackDetailModal(m);
  if (m.type === 'rename-thread') return renderRenameThreadModal(m);
  if (m.type === 'confirm-delete-thread') {
    const thread = (state.threadsByUser[state.user?.id] || []).find((item) => item.id === m.id);
    return renderConfirmModal(
      '删除会话',
      `确定删除会话“${thread?.title || ''}”吗？该会话内的消息与追问上下文将一并删除，且不可恢复。`,
      '删除会话',
      'confirm-delete-thread',
      m.id,
      'btn-danger',
    );
  }
  if (m.type === 'guide') return renderGuideModal();
  return '';
}

function searchDocs(query) {
  if (!state.user) return [];
  const kbIds = accessibleKbs().map((kb) => kb.id);
  const q = normalize(query);
  const results = [];

  state.docs.forEach((doc) => {
    if (doc.status !== 'success' || !kbIds.includes(doc.kbId)) return;
    const sections = doc.sections || [];
    if (!sections.length) return;
    const kb = getKbById(doc.kbId);
    const ownerName = getUserById(doc.owner)?.name || '';

    if (!q) {
      results.push({ doc, sec: sections[0], kb, ownerName, score: 0 });
      return;
    }

    let best = null;
    sections.forEach((sec) => {
      const title = normalize(sec.title);
      const content = normalize(sec.content || '');
      let score = 0;
      if (normalize(doc.title).includes(q)) score = Math.max(score, 3);
      if (title.includes(q)) score = Math.max(score, 2);
      if (content.includes(q)) score = Math.max(score, 1);
      if (score > 0 && (!best || score > best.score)) best = { sec, score };
    });

    if (best) results.push({ doc, sec: best.sec, kb, ownerName, score: best.score });
  });

  return results
    .sort((a, b) => (b.score - a.score) || (b.doc.updatedAt || '').localeCompare(a.doc.updatedAt || ''))
    .slice(0, 8);
}

function paletteItems() {
  return Array.from(document.querySelectorAll(
    '.search-palette [data-action="palette-ask"], .search-palette .palette-result',
  ));
}

function movePaletteSelection(delta) {
  const items = paletteItems();
  if (!items.length) return;
  let next = state.paletteIndex;
  if (next < 0 || next >= items.length) {
    next = delta > 0 ? 0 : items.length - 1;
  } else {
    next = (next + delta + items.length) % items.length;
  }
  state.paletteIndex = next;
  items.forEach((el, idx) => el.classList.toggle('palette-selected', idx === next));
  items[next].scrollIntoView({ block: 'nearest' });
}

function activatePaletteSelection() {
  const items = paletteItems();
  const el = items[state.paletteIndex];
  if (!el) return;
  if (el.matches('.palette-result')) {
    el.querySelector('[data-action="open-search-doc"]')?.click();
  } else {
    el.click();
  }
}

function renderSearchAsk(q, recent, suggestions) {
  return `<div class="palette-section">
    ${q
      ? `<button type="button" class="palette-ask-card" data-action="palette-ask" data-question="${esc(q)}">
          <span class="palette-ask-icon">${icon('send', 18)}</span>
          <span class="palette-ask-main"><strong>向知识库提问</strong><span>${esc(q)}</span></span>
          <span class="palette-enter">Enter</span>
        </button>`
      : '<div class="palette-empty">输入问题，向你有权访问的知识库提问。</div>'}
  </div>
  ${!q && recent.length
    ? `<div class="palette-section"><div class="palette-label">最近提问</div>${recent.map((item) => `<button type="button" class="palette-suggestion" data-action="palette-ask" data-question="${esc(item)}">${icon('clock', 14)} <span>${esc(item)}</span></button>`).join('')}</div>`
    : ''}
  ${suggestions.length
    ? `<div class="palette-section"><div class="palette-label">试试这样问</div>${suggestions.map((item) => `<button type="button" class="palette-suggestion" data-action="palette-ask" data-question="${esc(item)}">${icon('spark', 14)} <span>${esc(item)}</span></button>`).join('')}</div>`
    : ''}`;
}

function renderSearchDocs(q, results) {
  return `<div class="palette-section">
    <div class="palette-label">${q ? `搜索结果 ${results.length}` : '最近更新的文档片段'}</div>
    ${results.length
      ? results.map((r) => {
        const snippet = (r.sec.content || '').slice(0, 140);
        return `<div class="palette-result">
          <span class="palette-result-icon">${icon('file', 17)}</span>
          <div class="palette-result-main">
            <div class="palette-result-title">${esc(r.doc.title)} <span class="kb-chip sm"><span class="dot" style="background:${r.kb?.color || '#98a2b3'}"></span>${esc(r.kb?.name || '未知知识库')}</span></div>
            <div class="palette-result-meta">${esc(r.sec.title)} · ${esc(r.doc.updatedAt || '')}${r.ownerName ? ` · ${esc(r.ownerName)}` : ''}</div>
            <div class="palette-result-snippet">${esc(snippet)}</div>
          </div>
          <div class="palette-result-actions">
            <button type="button" class="btn btn-secondary btn-sm" data-action="open-search-doc" data-doc="${r.doc.id}" data-section="${esc(r.sec.title)}">查看</button>
            <button type="button" class="btn btn-ghost btn-sm" data-action="ask-search-doc" data-doc="${r.doc.id}" data-section="${esc(r.sec.title)}">提问</button>
          </div>
        </div>`;
      }).join('')
      : '<div class="palette-empty">没有找到可访问的文档片段。</div>'}
  </div>`;
}

function renderSearchModal(m) {
  const mode = m.mode || 'ask';
  const q = m.q || '';
  const recent = state.history
    .filter((h) => h.userId === state.user.id)
    .sort((a, b) => b.createdAt.localeCompare(a.createdAt))
    .slice(0, 4)
    .map((h) => h.question);
  const suggestions = getSuggestions()
    .filter((item) => !q || normalize(item).includes(normalize(q)))
    .slice(0, 4);
  const results = mode === 'docs' ? searchDocs(q) : [];

  return `<div class="modal-backdrop search-backdrop" data-action="close-modal">
    <div class="search-palette" role="dialog" aria-modal="true" aria-label="搜索或提问" tabindex="-1">
      <div class="search-palette-head">
        <div class="search-mode-tabs">
          <button type="button" class="search-mode ${mode === 'ask' ? 'active' : ''}" data-action="search-mode" data-mode="ask">${icon('chat', 15)} 问答案</button>
          <button type="button" class="search-mode ${mode === 'docs' ? 'active' : ''}" data-action="search-mode" data-mode="docs">${icon('search', 15)} 搜文档</button>
        </div>
        <button type="button" class="icon-btn" data-action="close-modal" title="关闭">${icon('close', 18)}</button>
      </div>
      <form class="search-form" data-form="search">
        <span class="search-form-icon">${icon('search', 20)}</span>
        <input id="search-input" name="query" data-filter="search-query" autocomplete="off" placeholder="${mode === 'ask' ? '输入问题，按 Enter 提问…' : '搜索有权限的文档、章节或片段…'}" value="${esc(q)}">
        <button class="btn btn-primary btn-sm" type="submit">${mode === 'ask' ? '提问' : '打开首条'}</button>
      </form>
      <div class="search-body">
        ${mode === 'ask' ? renderSearchAsk(q, recent, suggestions) : renderSearchDocs(q, results)}
      </div>
      <div class="search-foot"><span>↑↓ 选择 · Enter ${mode === 'ask' ? '提问' : '查看'}</span><span>Esc 关闭</span></div>
    </div>
  </div>`;
}

function modalShell(title, body, options = {}) {
  const { size = '', subtitle = '' } = options;
  return `<div class="modal-backdrop" data-action="close-modal">
    <div class="modal ${size}" role="dialog" aria-modal="true" aria-label="${esc(title)}" tabindex="-1">
      <div class="modal-head">
        <div><h2>${esc(title)}</h2>${subtitle ? `<p>${esc(subtitle)}</p>` : ''}</div>
        <button class="icon-btn" data-action="close-modal" title="关闭">${icon('close', 18)}</button>
      </div>
      <div class="modal-body">${body}</div>
    </div>
  </div>`;
}

function renderCitationContent(c) {
  const doc = state.docs.find((d) => d.id === c.docId);
  const currentSection = doc?.sections?.find((s) => s.title === c.section);
  const status = !doc
    ? { label: '文档已删除', className: 'mini-danger' }
    : doc.version !== c.version
      ? { label: '文档已更新', className: 'mini-warning' }
      : { label: '版本一致', className: 'mini-success' };

  return `<div class="citation-doc-head">
      <span class="file-icon ${doc ? doc.type.toLowerCase() : 'pdf'}">${icon('file', 20)}</span>
      <div><h3>${esc(c.docTitle)}</h3><div class="citation-doc-meta"><span class="kb-chip sm"><span class="dot" style="background:${kbColor(c.kbId)}"></span>${esc(c.kbName)}</span><span class="mono">${esc(c.version)}</span><span>${c.page ? `第 ${c.page} 页` : ''}</span></div></div>
    </div>
    <div class="citation-status ${doc ? '' : 'is-danger'}">${icon(doc ? 'check' : 'alert', 16)}<span>${!doc ? '该文档已被删除。以下是回答时保存的引用快照，用于追溯当时依据。' : doc.version !== c.version ? `文档已更新到 ${esc(doc.version)}；以下是回答时的版本快照。` : '当前引用与文档版本一致。'}</span></div>
    <div class="source-meta-grid">
      <div><span>来源知识库</span><strong>${esc(c.kbName)}</strong></div>
      <div><span>文档版本</span><strong class="mono">${esc(c.version)}</strong></div>
      <div><span>最后更新</span><strong>${esc(c.updatedAt || doc?.updatedAt || '—')}</strong></div>
      <div><span>负责人</span><strong>${esc(c.ownerName || getUserById(doc?.owner)?.name || '—')}</strong></div>
      <div><span>页码</span><strong>${c.page ? `第 ${c.page} 页` : '—'}</strong></div>
      <div><span>引用状态</span><strong>${status.label}</strong></div>
    </div>
    <div class="citation-quote"><div class="citation-quote-head"><span>${esc(c.section)}</span><span class="mini-badge ${status.className}">${status.label}</span></div><p>${esc(c.snippet)}</p></div>
    ${currentSection
      ? `<div class="drawer-section"><h4>当前文档章节内容</h4><div class="section-item"><span class="section-page">P${currentSection.page || '—'}</span><div><strong>${esc(currentSection.title)}</strong><p>${esc(currentSection.content)}</p></div></div></div>`
      : '<div class="empty-mini">当前文档不提供可预览的章节内容；引用快照仍然可用。</div>'}`;
}

function renderCitationDrawer(c) {
  const doc = state.docs.find((d) => d.id === c.docId);
  return `<div class="drawer-backdrop" data-action="close-drawer"></div>
  <aside class="drawer source-drawer" role="dialog" aria-modal="true" aria-label="引用原文" tabindex="-1">
    <div class="drawer-head">
      <div class="drawer-title"><span class="file-icon ${doc ? doc.type.toLowerCase() : 'pdf'}">${icon('file', 18)}</span><div><h2>引用原文</h2><span class="muted">${esc(c.docTitle)}</span></div></div>
      <button class="icon-btn" data-action="close-drawer" title="关闭">${icon('close', 18)}</button>
    </div>
    <div class="drawer-body">${renderCitationContent(c)}</div>
    <div class="drawer-foot drawer-foot-actions">
      <button class="btn btn-ghost btn-sm" data-action="copy-citation" data-doc="${esc(c.docId)}" data-section="${esc(c.section)}" data-version="${esc(c.version)}">${icon('copy', 15)} 复制引用</button>
      <button class="btn btn-secondary btn-sm" data-action="close-drawer">关闭</button>
    </div>
  </aside>`;
}

function renderCannedRepliesModal(m) {
  const body = `<div class="canned-list">${CANNED_REPLIES.map((r, i) => `<button type="button" class="canned-item" data-action="use-canned-reply" data-index="${i}"><strong>${esc(r.title)}</strong><span>${esc(r.text)}</span></button>`).join('')}</div>`;
  return modalShell('快捷回复', body, { subtitle: '选择后插入回复框，可继续修改' });
}

function renderCreateTicketModal(m) {
  const kbs = accessibleKbs();
  const body = `<form class="form-stack" data-form="create-ticket">
    <div class="field"><label for="ticket-question">问题描述</label><textarea id="ticket-question" name="question" rows="4" required placeholder="描述你遇到的问题，客服会在工单中看到原始问题和检索上下文。">${esc(m.question || '')}</textarea></div>
    <div class="field"><label for="ticket-kb">知识库范围</label><select id="ticket-kb" name="kb">${kbs.map((k) => `<option value="${k.id}">${esc(k.name)}</option>`).join('')}${kbs.length ? '' : '<option value="">暂无可访问知识库</option>'}</select></div>
    <div class="form-note">${icon('shield', 15)} 工单会保留原始问题、检索范围与引用快照。${m.citations?.length ? ` 本次将附带 ${m.citations.length} 个引用片段。` : ''}</div>
    <div class="modal-actions"><button type="button" class="btn btn-secondary" data-action="close-modal">取消</button><button type="submit" class="btn btn-primary">${icon('ticket', 16)} 创建工单</button></div>
  </form>`;
  return modalShell('创建工单', body, { subtitle: '用户主动转人工' });
}

function renderFeedbackReasonModal(m) {
  const reasons = ['答非所问', '引用不准确', '信息过时', '操作步骤不可执行', '其他'];
  const body = `<form class="form-stack" data-form="feedback-reason" data-msg="${m.messageId}">
    <div class="reason-grid">${reasons.map((r, i) => `<label class="reason-option"><input type="radio" name="reason" value="${r}" ${i === 0 ? 'checked' : ''}><span>${r}</span></label>`).join('')}</div>
    <div class="field"><label for="feedback-note">补充说明（可选）</label><textarea id="feedback-note" name="note" rows="3" placeholder="例如：引用中的版本已经过时"></textarea></div>
    <div class="modal-actions"><button type="button" class="btn btn-secondary" data-action="close-modal">取消</button><button type="submit" class="btn btn-primary">提交反馈</button></div>
  </form>`;
  return modalShell('这条回答哪里不好？', body, { subtitle: '反馈只记录，不会自动创建工单' });
}

function renderConfirmModal(title, text, label, action, id, buttonClass = 'btn-danger') {
  const body = `<div class="confirm-body">${icon('alert', 24)}<p>${esc(text)}</p></div>
    <div class="modal-actions"><button type="button" class="btn btn-secondary" data-action="close-modal">取消</button><button type="button" class="btn ${buttonClass}" data-action="${action}" data-id="${id}">${esc(label)}</button></div>`;
  return modalShell(title, body);
}

function renderReplaceDocModal(m) {
  const doc = state.docs.find((d) => d.id === m.docId);
  const body = `<form class="form-stack" data-form="replace-doc" data-id="${m.docId}">
    <div class="info-card">${icon('replace', 18)}<div><strong>替换《${esc(doc?.title || '')}》</strong><p>旧引用会保留快照并标注“已更新”；新问题使用替换后的内容。</p></div></div>
    <div class="field"><label for="replace-version">新版本号</label><input id="replace-version" name="version" value="${esc(nextVersion(doc?.version || 'v1.0'))}" placeholder="例如 v2.4"></div>
    <div class="field"><label for="replace-file">选择新文件（可选，演示环境仅模拟）</label><input id="replace-file" type="file" accept=".pdf,.md,.docx"></div>
    <div class="modal-actions"><button type="button" class="btn btn-secondary" data-action="close-modal">取消</button><button type="submit" class="btn btn-primary">${icon('replace', 16)} 开始替换</button></div>
  </form>`;
  return modalShell('替换文档', body, { subtitle: '快照式更新，保留历史引用' });
}

function renderCreateKbModal() {
  const colors = ['#2563eb', '#0f766e', '#b45309', '#7c3aed'];
  const body = `<form class="form-stack" data-form="create-kb">
    <div class="field"><label for="kb-name">知识库名称</label><input id="kb-name" name="name" required placeholder="例如：实验手册库"></div>
    <div class="field"><label for="kb-desc">描述</label><textarea id="kb-desc" name="description" rows="2" placeholder="这个知识库主要放什么内容？"></textarea></div>
    <div class="field"><label>主题色</label><div class="color-row">${colors.map((c, i) => `<label class="color-option" style="--c:${c}"><input type="radio" name="color" value="${c}" ${i === 0 ? 'checked' : ''}><span></span></label>`).join('')}</div></div>
    <div class="modal-actions"><button type="button" class="btn btn-secondary" data-action="close-modal">取消</button><button type="submit" class="btn btn-primary">${icon('plus', 16)} 创建知识库</button></div>
  </form>`;
  return modalShell('新建知识库', body, { subtitle: '创建后你将自动成为该库管理员' });
}

function renderAccountModal(m) {
  const editing = !!m.userId;
  const user = editing ? getUserById(m.userId) : null;
  const selectedRoles = editing ? user.roles : ['user'];
  const body = `<form class="form-stack" data-form="account-save" data-user="${editing ? user.id : ''}">
    <div class="field"><label for="account-name">姓名</label><input id="account-name" name="name" required value="${esc(user?.name || '')}" placeholder="例如：陈晓" ${editing ? 'disabled' : ''}></div>
    <div class="field"><label for="account-email">登录邮箱</label><input id="account-email" name="email" type="email" required value="${esc(user?.email || '')}" placeholder="name@demo.local" ${editing ? 'disabled' : ''}></div>
    ${editing ? '' : `<div class="field"><label for="account-password">初始密码（演示环境不校验）</label><input id="account-password" name="password" value="demo1234"></div>`}
    <div class="field"><label>全局角色</label>
      <div class="account-role-grid">
        ${ACCOUNT_ROLE_OPTIONS.map((role) => `<label class="account-role-option"><input type="checkbox" name="roles" value="${role.id}" ${selectedRoles.includes(role.id) ? 'checked' : ''}><span><strong>${esc(role.label)}</strong><small>${esc(role.desc)}</small></span></label>`).join('')}
      </div>
    </div>
    <div class="info-card compact">${icon('help', 16)}<div><strong>知识库成员关系不在这里设置</strong><p>新账号默认无知识库权限，请在“知识库 → 管理成员”中加入。</p></div></div>
    <div class="modal-actions"><button type="button" class="btn btn-secondary" data-action="close-modal">取消</button><button type="submit" class="btn btn-primary">${icon(editing ? 'check' : 'plus', 16)} ${editing ? '保存角色' : '创建账号'}</button></div>
  </form>`;
  return modalShell(editing ? '编辑账号角色' : '新建账号', body, { subtitle: editing ? '仅调整全局角色；知识库成员关系在知识库页维护' : '创建后可在登录页选择该演示账号' });
}

function renderKbMembersModal(m) {
  const kb = getKbById(m.kbId);
  if (!kb) return '';
  const body = `<form class="form-stack" data-form="kb-members" data-kb="${kb.id}">
    <div class="member-list">${state.users.map((u) => {
      const isKbAdmin = kb.admins.includes(u.id);
      const checked = kb.members.includes(u.id);
      const disabled = isKbAdmin || u.id === state.user.id;
      return `<label class="member-option ${disabled ? 'disabled' : ''}"><input type="checkbox" name="members" value="${u.id}" ${checked ? 'checked' : ''} ${disabled ? 'disabled' : ''}><span class="avatar xs" style="background:${u.color}">${u.initials}</span><span class="member-main"><strong>${esc(u.name)}</strong><span>${esc(u.roleLabel)}${isKbAdmin ? ' · 管理员' : ''}</span></span>${disabled ? `<span class="mini-badge">${u.id === state.user.id ? '当前' : '管理员'}</span>` : ''}</label>`;
    }).join('')}</div>
    <div class="form-note">${icon('shield', 15)} 成员关系决定检索范围；管理员始终保留访问权限。</div>
    <div class="modal-actions"><button type="button" class="btn btn-secondary" data-action="close-modal">取消</button><button type="submit" class="btn btn-primary">保存成员</button></div>
  </form>`;
  return modalShell(`管理成员 · ${kb.name}`, body);
}

function renderHistoryDetailModal(m) {
  const h = state.history.find((x) => x.id === m.id);
  if (!h) return '';
  const meta = historyTypeMeta(h);
  const body = `<div class="history-detail">
    <div class="history-detail-head"><span class="badge ${meta.className}">${meta.label}</span><span class="muted">${esc(getUserById(h.userId)?.name || '—')} · ${esc(h.createdAt)}</span>${h.feedback ? `<span class="feedback-pill ${h.feedback}">${h.feedback === 'up' ? icon('thumbUp', 14) : icon('thumbDown', 14)} ${h.feedback === 'up' ? '有帮助' : '没帮助'}</span>` : ''}</div>
    ${h.contextQuestion ? `<div class="ticket-block"><h4>追问自</h4><div class="question-card">${esc(h.contextQuestion)}</div></div>` : ''}
    <div class="ticket-block"><h4>问题</h4><div class="question-card">${esc(h.question)}</div></div>
    ${h.clarification ? `<div class="ticket-block"><h4>补充信息</h4><div class="question-card">${esc(h.clarification)}</div></div>` : ''}
    <div class="ticket-block"><h4>回答</h4><div class="answer-snippet answer-text">${richText(h.answer || '—')}</div>${h.feedbackReason ? `<p class="history-feedback-reason">反馈原因：${esc(h.feedbackReason)}</p>` : ''}</div>
    ${h.citations?.length ? `<div class="ticket-block"><h4>引用来源</h4>${renderCitations(h.citations)}</div>` : ''}
    ${h.workflow?.length ? `<div class="ticket-block"><h4>检索过程</h4>${renderWorkflow(h.workflow)}</div>` : ''}
    ${h.ticketId ? `<div class="ticket-block"><h4>关联工单</h4><button class="btn btn-secondary btn-sm" data-action="open-ticket" data-id="${esc(h.ticketId)}">${icon('ticket', 15)} 查看工单 ${esc(h.ticketId)}</button></div>` : ''}
    <div class="modal-actions">
      <button type="button" class="btn btn-ghost btn-sm" data-action="copy-history-answer" data-id="${h.id}">${icon('copy', 15)} 复制回答</button>
      <button type="button" class="btn btn-ghost btn-sm" data-action="reask-history" data-id="${h.id}">${icon('chat', 15)} 再次提问</button>
      ${isGlobalAdmin() && state.historyFilter.scope === 'all' && h.userId !== state.user.id ? '' : `<button type="button" class="btn btn-danger-ghost btn-sm" data-action="delete-history" data-id="${h.id}">${icon('trash', 15)} 删除记录</button>`}
    </div>
  </div>`;
  return modalShell('历史详情', body, { size: 'modal-lg', subtitle: '回看当时的提问、回答与引用' });
}

function renderFeedbackDetailModal(m) {
  const f = state.feedbacks.find((x) => x.id === m.id);
  if (!f) return '';
  const u = getUserById(f.userId);
  const body = `<div class="feedback-detail">
    <div class="feedback-detail-head"><span class="feedback-pill ${f.type}">${f.type === 'up' ? icon('thumbUp', 14) : icon('thumbDown', 14)} ${f.type === 'up' ? '有帮助' : '没帮助'}</span>${f.reason ? `<span class="mini-badge">${esc(f.reason)}</span>` : ''}<span class="muted">${esc(f.createdAt)} · ${esc(u?.name || '—')}</span></div>
    <div class="ticket-block"><h4>问题</h4><div class="question-card">${esc(f.question)}</div></div>
    <div class="ticket-block"><h4>回答</h4><div class="answer-snippet">${esc(f.answer || '—')}</div></div>
    <div class="ticket-block"><h4>知识库</h4>${f.kbName ? `<span class="kb-chip sm">${esc(f.kbName)}</span>` : '<span class="muted">—</span>'}</div>
    ${f.citations?.length ? `<div class="ticket-block"><h4>引用</h4>${renderCitations(f.citations)}</div>` : ''}
  </div>`;
  return modalShell('反馈详情', body, { size: 'modal-lg' });
}

function renderRenameThreadModal(m) {
  const thread = (state.threadsByUser[state.user?.id] || []).find((item) => item.id === m.id);
  if (!thread) return '';
  const body = `<form class="form-stack" data-form="rename-thread" data-id="${thread.id}">
    <div class="field"><label for="thread-title">会话名称</label><input id="thread-title" name="title" maxlength="40" required value="${esc(thread.title)}" placeholder="例如：测试环境部署排查"></div>
    <p class="form-hint">${icon('help', 13)} 只影响会话列表中的名称，不改变已有消息。</p>
    <div class="modal-actions"><button type="button" class="btn btn-secondary" data-action="close-modal">取消</button><button type="submit" class="btn btn-primary">${icon('check', 16)} 保存名称</button></div>
  </form>`;
  return modalShell('重命名会话', body, { subtitle: '给这段对话一个更好找的名字' });
}

function renderGuideModal() {
  const steps = [
    ['进入首页', '从全屏介绍页点击“进入登录”，以林晓进入首页工作台；首页可直接提问或进入问答'],
    ['有据回答', '点击“测试环境部署失败…” → 流式回答，可停止/重新生成；回答下方可一键返回首页；Cmd/Ctrl+K 全局搜索'],
    ['多会话', '问答页打开“会话”菜单 → 新建/切换会话；支持置顶、重命名、删除；每个会话独立保存消息与追问上下文'],
    ['个性化设置', '首页右上角“个性化” → 切换浅色/深色/跟随系统、背景色调、主题色、减少动效、默认页面，并导出历史'],
    ['体验权限隔离', '问“VPN 连不上怎么排查？” → 无运维库权限 → 拒答 + 自动建单'],
    ['手动转人工', '点击“转人工” → 创建工单，附带原始问题与引用快照'],
    ['工单闭环', '切换王客服 → 工单中心 → 按最近更新排序、查看时间线与预计回复；内部备注/快捷回复/通知中心'],
    ['维护文档', '切换陈老师 → 文档管理 → 拖拽/多选上传，观察队列；页数/大小校验、失败重试、替换与负责人转交'],
    ['知识库回收站', '知识库页删除一个库 → 输入名称确认 → 回收站 30 天 → 恢复；超期永久删除'],
    ['用文档提问', '打开文档详情 → 查看章节结构 → 点击“用文档提问”，问题自动填入输入框'],
    ['观察引用快照', '替换文档后切回林晓 → 旧引用显示“已更新”'],
    ['填写反馈', '点踩选择原因；再次点击可取消或切换'],
    ['历史记录', '进入历史记录 → 用日期或关键词筛选 → 查看详情、再次提问或删除'],
    ['范围外问题', '问“今天午饭吃什么？” → 拒答，不建单'],
    ['全局管理员', '切换周老师 → 独立全局工作台、账号与角色、全库文档；工单仅查看，全部历史/反馈可筛选'],
  ];
  const body = `<div class="guide-intro">${icon('spark', 20)}<p>建议按下面顺序体验，覆盖权限、引用、转人工、文档流水线、反馈与历史记录。所有数据仅保存在浏览器本地。</p></div>
    <div class="guide-steps">${steps.map((s, i) => `<div class="guide-step"><span class="guide-index">${String(i + 1).padStart(2, '0')}</span><div><strong>${esc(s[0])}</strong><p>${esc(s[1])}</p></div></div>`).join('')}</div>
    <div class="modal-actions"><button type="button" class="btn btn-secondary" data-action="reset-demo">${icon('reset', 16)} 重置演示数据</button><button type="button" class="btn btn-primary" data-action="close-modal">开始体验</button></div>`;
  return modalShell('演示指南', body, { size: 'modal-lg', subtitle: '15 个场景，约 4 分钟' });
}

/* ------------------------------
   14. 抽屉
   ------------------------------ */

function renderDrawer() {
  if (!state.drawer) return '';
  if (state.drawer.type === 'doc') {
    const doc = state.docs.find((d) => d.id === state.drawer.id);
    return doc ? renderDocDrawer(doc) : '';
  }
  if (state.drawer.type === 'ticket') {
    const ticket = state.tickets.find((t) => t.id === state.drawer.id);
    return ticket ? renderTicketDrawer(ticket) : '';
  }
  if (state.drawer.type === 'citation') {
    return renderCitationDrawer(state.drawer.citation);
  }
  if (state.drawer.type === 'settings') {
    return renderSettingsDrawer();
  }
  return '';
}

function renderSettingsDrawer() {
  const prefs = state.prefs;
  const dark = resolvedTheme() === 'dark';
  const bg = BG_OPTIONS.find((item) => item.id === prefs.background) || BG_OPTIONS[0];
  const accent = ACCENT_OPTIONS.find((item) => item.id === prefs.accent) || ACCENT_OPTIONS[0];
  const ownHistoryCount = state.history.filter((h) => h.userId === state.user.id).length;
  const themeLabel = prefs.theme === 'system'
    ? `跟随系统（当前${dark ? '深色' : '浅色'}）`
    : (prefs.theme === 'dark' ? '深色' : '浅色');

  return `<div class="drawer-backdrop" data-action="close-drawer"></div>
  <aside class="drawer settings-drawer" role="dialog" aria-modal="true" aria-label="个性化设置" tabindex="-1">
    <div class="drawer-head">
      <div class="drawer-title">
        <span class="settings-head-icon">${icon('settings', 19)}</span>
        <div><span class="settings-eyebrow">PREFERENCES</span><h2>个性化设置</h2><p class="settings-sub">调整外观与默认行为，设置自动保存在当前浏览器。</p></div>
      </div>
      <button class="icon-btn" data-action="close-drawer" title="关闭">${icon('close', 18)}</button>
    </div>
    <div class="drawer-body settings-body">
      <section class="settings-section">
        <div class="settings-section-head">
          <span class="settings-section-icon">${icon('spark', 17)}</span>
          <div><h3>外观</h3><p>选一套顺眼的背景与强调色，立即生效。</p></div>
        </div>

        <div class="settings-field">
          <div class="settings-field-head"><strong>主题模式</strong><span>当前：${esc(themeLabel)}</span></div>
          <div class="theme-options">
            <button class="theme-option ${prefs.theme === 'light' ? 'active' : ''}" data-action="set-theme" data-value="light" aria-pressed="${prefs.theme === 'light'}">${icon('sun', 16)}<span>浅色</span></button>
            <button class="theme-option ${prefs.theme === 'dark' ? 'active' : ''}" data-action="set-theme" data-value="dark" aria-pressed="${prefs.theme === 'dark'}">${icon('moon', 16)}<span>深色</span></button>
            <button class="theme-option ${prefs.theme === 'system' ? 'active' : ''}" data-action="set-theme" data-value="system" aria-pressed="${prefs.theme === 'system'}">${icon('monitor', 16)}<span>跟随系统</span></button>
          </div>
        </div>

        <div class="settings-field">
          <div class="settings-field-head"><strong>背景色调</strong><span>当前：${esc(bg.label)}</span></div>
          <div class="bg-options">
            ${BG_OPTIONS.map((item) => `<button class="bg-option ${item.id === prefs.background ? 'active' : ''}" data-action="set-bg" data-value="${item.id}" aria-pressed="${item.id === prefs.background}">
              <span class="bg-preview" style="background:${dark ? item.dark : item.color}"><i></i><i></i><i></i></span>
              <span class="bg-option-label">${esc(item.label)}${item.id === prefs.background ? icon('check', 12) : ''}</span>
            </button>`).join('')}
          </div>
          <p class="settings-note">${icon('help', 12)} 深色模式会自动使用对应的深色版本。</p>
        </div>

        <div class="settings-field">
          <div class="settings-field-head"><strong>主题色</strong><span>当前：${esc(accent.label)}</span></div>
          <div class="accent-options">
            ${ACCENT_OPTIONS.map((item) => `<button class="accent-option ${item.id === prefs.accent ? 'active' : ''}" data-action="set-accent" data-value="${item.id}" aria-pressed="${item.id === prefs.accent}">
              <span class="accent-dot" style="background:${item.color}">${item.id === prefs.accent ? icon('check', 13) : ''}</span>
              <span>${esc(item.label)}</span>
            </button>`).join('')}
          </div>
        </div>

        <div class="settings-row">
          <div class="settings-row-main"><strong>减少动效</strong><span>关闭页面切换与弹窗过渡，适合低性能设备或对动效敏感的用户。</span></div>
          <button type="button" class="toggle-switch ${prefs.reduceMotion ? 'on' : ''}" role="switch" aria-checked="${prefs.reduceMotion}" aria-label="减少动效" data-action="toggle-motion"><span></span></button>
        </div>
      </section>

      <section class="settings-section">
        <div class="settings-section-head">
          <span class="settings-section-icon">${icon('home', 17)}</span>
          <div><h3>工作台偏好</h3><p>决定下次登录或切换身份时先看到什么。</p></div>
        </div>
        <div class="settings-row column">
          <div class="settings-row-main"><strong>登录后默认进入</strong><span>直接在首页看概览，或直接开始提问。</span></div>
          <div class="settings-segment">
            <button class="${prefs.defaultView === 'home' ? 'active' : ''}" data-action="set-default-view" data-value="home" aria-pressed="${prefs.defaultView === 'home'}">${icon('home', 14)} 首页工作台</button>
            <button class="${prefs.defaultView === 'qa' ? 'active' : ''}" data-action="set-default-view" data-value="qa" aria-pressed="${prefs.defaultView === 'qa'}">${icon('chat', 14)} 问答助手</button>
          </div>
        </div>
        <div class="settings-tip">${icon('help', 13)} 首页卡片仍会按当前角色展示，因此普通用户、客服与管理员看到的内容不同。</div>
      </section>

      <section class="settings-section">
        <div class="settings-section-head">
          <span class="settings-section-icon">${icon('database', 17)}</span>
          <div><h3>数据与演示</h3><p>导出问答记录，或恢复演示环境。</p></div>
        </div>
        <div class="settings-actions">
          <button class="settings-action" data-action="export-history">
            <span class="settings-action-icon">${icon('download', 17)}</span>
            <span class="settings-action-main"><strong>导出我的问答历史</strong><small>${ownHistoryCount} 条记录 · JSON 文件，含回答与引用快照</small></span>
            ${icon('chevronRight', 15)}
          </button>
          <button class="settings-action" data-action="clear-history" ${ownHistoryCount ? '' : 'disabled'}>
            <span class="settings-action-icon">${icon('trash', 17)}</span>
            <span class="settings-action-main"><strong>清空我的问答历史</strong><small>删除后不可恢复，可通过重置演示数据恢复种子记录</small></span>
            ${icon('chevronRight', 15)}
          </button>
          <button class="settings-action" data-action="settings-reset-demo">
            <span class="settings-action-icon">${icon('reset', 17)}</span>
            <span class="settings-action-main"><strong>重置演示数据</strong><small>文档、工单、反馈与历史恢复为初始状态</small></span>
            ${icon('chevronRight', 15)}
          </button>
          <button class="settings-action" data-action="reset-preferences">
            <span class="settings-action-icon">${icon('settings', 17)}</span>
            <span class="settings-action-main"><strong>恢复默认设置</strong><small>背景、主题色、动效与默认页面恢复初始值</small></span>
            ${icon('chevronRight', 15)}
          </button>
        </div>
      </section>
    </div>
    <div class="drawer-foot settings-foot">
      <span class="settings-saved">${icon('check', 14)} 设置已自动保存</span>
      <button class="btn btn-primary btn-sm" data-action="close-drawer">完成</button>
    </div>
  </aside>`;
}

function renderDocDrawer(doc) {
  const kb = getKbById(doc.kbId);
  const canManage = isAdmin() && adminKbs().some((item) => item.id === doc.kbId);
  return `<div class="drawer-backdrop" data-action="close-drawer"></div>
  <aside class="drawer" role="dialog" aria-modal="true" aria-label="详情" tabindex="-1">
    <div class="drawer-head">
      <div class="drawer-title"><span class="file-icon ${doc.type.toLowerCase()}">${icon('file', 18)}</span><div><h2>${esc(doc.title)}</h2><span class="mono muted">${doc.id}</span></div></div>
      <button class="icon-btn" data-action="close-drawer" title="关闭">${icon('close', 18)}</button>
    </div>
    <div class="drawer-body">
      <div class="drawer-status-row">${renderDocStatus(doc.status)}<span class="muted">最近更新 ${esc(doc.updatedAt)}</span></div>
      <div class="meta-grid">
        <div><span>知识库</span><strong>${kb ? esc(kb.name) : '—'}</strong></div>
        <div><span>版本</span><strong class="mono">${esc(doc.version)}</strong></div>
        <div><span>类型 / 大小</span><strong>${esc(doc.type)} · ${esc(doc.size)}</strong></div>
        <div><span>页数</span><strong>${doc.pages ? `${doc.pages} 页` : '—'}</strong></div>
        <div><span>文件哈希</span><strong class="mono">${esc(doc.hash)}</strong></div>
        <div><span>上传人</span><strong>${esc(getUserById(doc.owner)?.name || '—')}</strong></div>
      </div>
      ${doc.status === 'failed' ? `<div class="error-card"><div class="error-card-head">${icon('alert', 18)} 解析失败</div><p>${esc(doc.error || '未知错误')}</p><div class="error-card-foot">系统已自动重试 2 次，仍失败。可在下方手动重试。</div></div>` : ''}
      ${doc.status === 'parsing' || doc.status === 'pending' ? `<div class="info-card">${icon('clock', 18)}<div><strong>${doc.status === 'pending' ? '等待解析' : '正在解析'}</strong><p>解析 → 清洗 → 切片 → 异步向量化。完成后状态会变为“已就绪”。</p></div></div>` : ''}
      ${doc.sections?.length ? `<div class="drawer-section"><h4>章节结构 <span>${doc.sections.length}</span></h4><div class="section-list">${doc.sections.map((s) => `<div class="section-item"><span class="section-page">P${s.page || '—'}</span><div><strong>${esc(s.title)}</strong><p>${esc((s.content || '').slice(0, 90))}${(s.content || '').length > 90 ? '…' : ''}</p></div></div>`).join('')}</div></div>` : ''}
      ${doc.status === 'success' ? '<div class="drawer-section"><h4>引用定位</h4><p class="muted">回答引用会保存章节、页码与版本快照；文档替换或删除后，历史引用仍可查看。</p></div>' : ''}
    </div>
    <div class="drawer-foot drawer-foot-actions">
      ${doc.status === 'failed' && canManage ? `<button class="btn btn-primary" data-action="doc-action" data-op="retry" data-id="${doc.id}">${icon('refresh', 16)} 手动重试</button>` : ''}
      ${doc.status === 'success' ? `<button class="btn btn-primary" data-action="ask-doc" data-id="${doc.id}">${icon('chat', 16)} 用文档提问</button>` : ''}
      ${doc.status === 'success' && canManage ? `<button class="btn btn-secondary" data-action="doc-action" data-op="reindex" data-id="${doc.id}">${icon('refresh', 16)} 重新索引</button><button class="btn btn-secondary" data-action="doc-action" data-op="replace" data-id="${doc.id}">${icon('replace', 16)} 替换</button><button class="btn btn-ghost" data-action="transfer-doc" data-id="${doc.id}">${icon('user', 16)} 转交负责人</button>` : ''}
      ${canManage ? `<button class="btn btn-danger-ghost" data-action="doc-action" data-op="delete" data-id="${doc.id}">${icon('trash', 16)} 删除</button>` : ''}
    </div>
  </aside>`;
}

function renderTicketTimeline(t) {
  const replied = t.status === 'replied'
    || t.status === 'closed'
    || (t.status === 'cancelled' && t.messages.some((m) => m.sender !== t.creator && m.sender !== 'system'));
  const closed = t.status === 'closed';
  const cancelled = t.status === 'cancelled';
  return `<div class="ticket-timeline">
    <div class="tl-step done"><span class="tl-dot"></span><span>已提交</span></div>
    <div class="tl-line ${replied ? 'done' : ''}"></div>
    <div class="tl-step ${replied ? 'done' : (t.status === 'pending' ? 'current' : '')}"><span class="tl-dot"></span><span>客服回复</span></div>
    <div class="tl-line ${closed || cancelled ? 'done' : ''}"></div>
    <div class="tl-step ${closed ? 'done' : (cancelled ? 'cancelled' : '')}"><span class="tl-dot"></span><span>${cancelled ? '已取消' : '已关闭'}</span></div>
  </div>`;
}

function renderTicketDrawer(t) {
  const st = ticketStatusMeta(t.status);
  const creator = getUserById(t.creator);
  const canReply = canReplyTicket() && isOpenTicket(t);
  const isCreator = t.creator === state.user.id;
  const mode = state.ticketMode || 'reply';
  const visibleMessages = t.messages.filter((msg) => canViewAllTickets() || !msg.internal);
  const kb = t.kbId ? getKbById(t.kbId) : null;
  const scope = t.scopeKbs?.length ? t.scopeKbs.join('、') : (kb ? kb.name : '—');

  return `<div class="drawer-backdrop" data-action="close-drawer"></div>
  <aside class="drawer" role="dialog" aria-modal="true" aria-label="详情" tabindex="-1">
    <div class="drawer-head">
      <div class="drawer-title"><span class="ticket-row-icon ${st.className}">${icon('ticket', 18)}</span><div><h2>${esc(t.subject)}</h2><span class="mono muted">${t.id}</span></div></div>
      <button class="icon-btn" data-action="close-drawer" title="关闭">${icon('close', 18)}</button>
    </div>
    <div class="drawer-body">
      <div class="drawer-status-row"><span class="status-badge ${st.className}"><span class="dot"></span>${st.label}</span><span class="source-pill ${t.source}">${t.source === 'auto' ? '自动建单' : '手动建单'}</span><span class="muted">更新于 ${esc(t.updatedAt)}</span></div>
      ${renderTicketTimeline(t)}
      ${isOpenTicket(t) ? `<div class="ticket-owner-note">${icon('user', 14)} ${t.status === 'pending' ? '客服团队会尽快处理 · 预计 1 个工作日内回复' : '客服已回复，未关闭或未取消前可继续补充'}</div>` : ''}
      <div class="meta-grid">
        <div><span>创建人</span><strong>${esc(creator?.name || '—')}</strong></div>
        <div><span>创建时间</span><strong>${esc(t.createdAt)}</strong></div>
        <div><span>检索范围</span><strong>${esc(scope)}</strong></div>
        <div><span>转人工原因</span><strong>${esc(t.reason || '—')}</strong></div>
      </div>
      ${canViewAllTickets() ? renderCustomerContext(t) : ''}
      <div class="ticket-block"><h4>原始问题</h4><div class="question-card">${esc(t.question)}</div></div>
      <div class="ticket-block"><h4>AI 检索上下文</h4>${t.citations?.length ? renderCitations(t.citations) : '<div class="empty-mini">AI 未检索到可引用片段；工单保留了检索范围与拒答原因。</div>'}</div>
      ${canViewAllTickets() ? renderRelatedTickets(t) : ''}
      <div class="ticket-block"><h4>消息记录 <span>${visibleMessages.length}</span></h4><div class="thread">${visibleMessages.map((msg) => renderThreadMessage(msg, t)).join('')}</div></div>
    </div>
    <div class="drawer-foot">
      ${t.status === 'closed' || t.status === 'cancelled'
        ? `<div class="closed-note">${icon(t.status === 'cancelled' ? 'close' : 'check', 16)} ${t.status === 'cancelled' ? '工单已取消，历史记录已保留。' : '工单已关闭，历史记录已保留。'}</div>`
        : canReply
          ? `<form class="reply-form" data-form="ticket-reply" data-ticket="${t.id}">
              <div class="ticket-mode-tabs">
                <button type="button" class="ticket-mode ${mode === 'reply' ? 'active' : ''}" data-action="ticket-mode" data-mode="reply">回复用户</button>
                <button type="button" class="ticket-mode ${mode === 'note' ? 'active' : ''}" data-action="ticket-mode" data-mode="note">内部备注</button>
              </div>
              <textarea id="ticket-reply-input" name="reply" rows="2" placeholder="${mode === 'note' ? '内部备注（用户不可见）…' : '回复用户，说明处理结果或需要补充的信息…'}" required>${esc(state.ticketDraft)}</textarea>
              <input type="file" id="ticket-attach-${t.id}" data-ticket="${t.id}" hidden>
              <div class="reply-actions">
                ${mode === 'reply' ? `<button type="button" class="btn btn-ghost btn-sm" data-action="open-canned-replies" data-id="${t.id}">${icon('spark', 15)} 快捷回复</button>` : ''}
                ${mode === 'reply' ? `<button type="button" class="btn btn-ghost btn-sm" data-action="open-ticket-upload" data-id="${t.id}">${icon('paperclip', 15)} 添加附件</button>` : ''}
                ${isCreator ? `<button type="button" class="btn btn-danger-ghost btn-sm" data-action="open-cancel-ticket" data-id="${t.id}">取消工单</button>` : ''}
                <button type="button" class="btn btn-secondary btn-sm" data-action="open-close-ticket" data-id="${t.id}">关闭工单</button>
                <button type="submit" class="btn btn-primary btn-sm">${icon('send', 15)} ${mode === 'note' ? '保存备注' : '发送回复'}</button>
              </div>
            </form>`
          : isCreator
            ? `<form class="reply-form" data-form="ticket-user-reply" data-ticket="${t.id}">
                <textarea name="reply" rows="2" placeholder="补充说明（未关闭或未取消前可继续回复）…" required></textarea>
                <input type="file" id="ticket-attach-${t.id}" data-ticket="${t.id}" hidden>
                <div class="reply-actions">
                  <button type="button" class="btn btn-ghost btn-sm" data-action="open-ticket-upload" data-id="${t.id}">${icon('paperclip', 15)} 添加附件</button>
                  <button type="button" class="btn btn-danger-ghost btn-sm" data-action="open-cancel-ticket" data-id="${t.id}">取消工单</button>
                  <button type="submit" class="btn btn-primary btn-sm">${icon('send', 15)} 发送补充</button>
                </div>
              </form>`
            : `<div class="closed-note">${icon('lock', 16)} 当前身份可查看工单；回复和关闭需要客服角色。</div>`}
    </div>
  </aside>`;
}

function renderCustomerContext(t) {
  const creator = getUserById(t.creator);
  if (!creator) return '';
  const kbs = state.kbs.filter((kb) => kb.members.includes(creator.id));
  return `<div class="customer-context">
    <span class="avatar sm" style="background:${creator.color}">${creator.initials}</span>
    <div><strong>${esc(creator.name)} · ${esc(creator.roleLabel)}</strong><span>可访问：${kbs.map((kb) => esc(kb.name)).join('、') || '无知识库'}</span></div>
  </div>`;
}

function renderRelatedTickets(t) {
  const related = state.tickets
    .filter((x) => x.id !== t.id && (x.creator === t.creator || similarQuestion(x.question, t.question)))
    .sort((a, b) => (b.updatedAt || b.createdAt).localeCompare(a.updatedAt || a.createdAt))
    .slice(0, 3);

  return `<div class="ticket-block"><h4>相关历史工单</h4>
    ${related.length
      ? `<div class="related-tickets">${related.map((x) => {
        const meta = ticketStatusMeta(x.status);
        return `<button type="button" class="related-ticket" data-action="open-ticket" data-id="${x.id}">
          <span class="mono">${x.id}</span>
          <span class="related-subject">${esc(x.subject)}</span>
          <span class="status-badge ${meta.className}"><span class="dot"></span>${meta.label}</span>
        </button>`;
      }).join('')}</div>`
      : '<div class="empty-mini">暂无相关历史工单</div>'}
  </div>`;
}

function renderThreadMessage(msg, ticket) {
  if (msg.sender === 'system') {
    return `<div class="thread-system">${esc(msg.text)}<span>${msg.time}</span></div>`;
  }
  const u = getUserById(msg.sender);
  const mine = msg.sender === state.user.id;
  const internal = !!msg.internal;
  return `<div class="thread-msg ${mine ? 'mine' : 'other'}">
    <span class="avatar xs" style="background:${u?.color || '#667085'}">${u?.initials || '?'}</span>
    <div class="thread-bubble-wrap"><div class="thread-name">${esc(u?.name || '未知用户')} <span>${msg.time}</span></div><div class="thread-bubble ${internal ? 'internal-note' : ''}">${internal ? '<span class="internal-badge">内部备注</span>' : ''}${esc(msg.text)}${msg.attachment ? `<span class="thread-attachment">${icon('paperclip', 12)} ${esc(msg.attachment)}</span>` : ''}</div></div>
  </div>`;
}

/* ------------------------------
   15. 问答逻辑（模拟 RAG / 工作流）
   ------------------------------ */

function step(label, detail, status = 'done', ms = 100) {
  return { label, detail, status, ms };
}

function findDoc(kbId, keyword) {
  return state.docs.find((doc) => (
    doc.kbId === kbId
    && doc.status === 'success'
    && normalize(doc.title).includes(normalize(keyword))
  ));
}

function citationFrom(doc, sectionTitle) {
  const sec = doc.sections?.find((s) => s.title === sectionTitle)
    || doc.sections?.[0]
    || { title: '全文', page: null, content: '' };
  const content = sec.content || '';
  return {
    docId: doc.id,
    docTitle: doc.title,
    kbId: doc.kbId,
    kbName: getKbById(doc.kbId)?.name || '未知知识库',
    section: sec.title,
    page: sec.page,
    snippet: content.length > 110 ? `${content.slice(0, 110)}…` : content,
    version: doc.version,
    updatedAt: doc.updatedAt,
    ownerName: getUserById(doc.owner)?.name || '',
  };
}

function answerPayload(data, cacheKey) {
  const payload = { type: 'answer', cached: false, ...data };
  if (cacheKey) state.answerCache.set(cacheKey, clone(payload));
  return payload;
}

function fallbackSearch(query, kbs) {
  const kbIds = kbs.map((kb) => kb.id);
  const q = normalize(query);
  const terms = ['缓存键', '缓存', '检索优化', '向量', '切片', '权限', '账号', '接口', '数据库', 'vpn', '入职', '电脑', '门禁', '部署', '环境', '服务', '工单', '知识库'];
  let best = null;

  state.docs.forEach((doc) => {
    if (doc.status !== 'success' || !kbIds.includes(doc.kbId)) return;
    (doc.sections || []).forEach((sec) => {
      const title = normalize(sec.title).replace(/^\d+/, '');
      const content = normalize(sec.content || '');
      let score = 0;
      if (title && (q.includes(title) || title.includes(q))) score += 3;
      terms.forEach((term) => {
        if (q.includes(term) && (title.includes(term) || content.includes(term))) score += 1;
      });
      if (score > 0 && (!best || score > best.score)) {
        best = { doc, sec, score };
      }
    });
  });

  return best;
}

function noEvidenceAnswer(question, reason, kbs) {
  const hidden = kbs.length < state.kbs.length;
  const ticketResult = ensureTicket({
    question,
    reason: hidden ? `${reason}（当前权限范围内）` : reason,
    citations: [],
    source: 'auto',
    kbId: null,
    scopeKbs: kbs.map((kb) => kb.name),
  });
  const hint = hidden ? '如果你认为应该能访问相关资料，请联系知识库管理员确认权限。' : '';
  const answer = `我在你有权访问的知识库中没有找到足够依据来回答这个问题。为避免编造操作步骤，我先不给出具体做法。${ticketResult.merged ? '相似问题已合并到工单' : '已为你创建工单'} **${ticketResult.ticket.id}**，客服会补充处理。${hint}`;

  return {
    type: 'refusal',
    scope: 'no-evidence',
    answer,
    workflow: [
      step('问题分类', '支持范围 · 需要检索', 'done', 120),
      step('查询改写', '提取关键词并扩展同义词', 'done', 70),
      step('检索', `检索 ${kbs.length} 个知识库 · 命中 0 个片段`, 'warn', 240),
      step('证据判断', '无证据，禁止自由生成', 'warn', 110),
      step('分支判断', ticketResult.merged ? '合并到已有未关闭工单' : '自动创建工单', 'info', 40),
    ],
    ticket: ticketResult.ticket,
    merged: ticketResult.merged,
  };
}

function resolveAnswer(rawQuery, options = {}) {
  const q = normalize(rawQuery);
  const kbs = accessibleKbs();
  const kbIds = kbs.map((kb) => kb.id);
  const cacheKey = `${q}|${[...kbIds].sort().join(',')}`;
  const cached = state.answerCache.get(cacheKey);

  if (cached && !options.clarified) {
    const payload = clone(cached);
    payload.cached = true;
    payload.workflow = [step('缓存命中', '同权限组合命中高频问题缓存', 'done', 18), ...payload.workflow];
    return payload;
  }

  // 问候
  if (/^(你好|您好|hi|hello|嗨|在吗)$/.test(q)) {
    return {
      type: 'refusal',
      scope: 'out',
      answer: '你好，我是知航知识助手。你可以直接描述产品使用、部署、账号权限或故障排查问题，我会在你有权访问的知识库中查找依据。',
      workflow: [
        step('问题分类', '问候语 · 非支持类问题', 'info', 60),
        step('分支判断', '引导用户描述具体问题，不创建工单', 'info', 10),
      ],
    };
  }

  // 范围外
  const outTerms = ['天气', '午饭', '午餐', '吃什么', '股票', '电影', '闲聊', '你是谁', '报销', '工资', '招聘'];
  if (outTerms.some((term) => q.includes(term))) {
    return {
      type: 'refusal',
      scope: 'out',
      answer: '这个问题不在内部技术支持范围内。我是知识库问答助手，主要回答产品使用、部署、账号权限和故障排查相关问题。你可以换个问法，或直接创建工单。',
      workflow: [
        step('问题分类', '范围外 · 闲聊/非支持类问题', 'warn', 90),
        step('分支判断', '拒答，不创建工单', 'info', 10),
      ],
    };
  }

  const hasEnv = /(生产|测试|开发|预发|本地|v\d|版本|环境)/.test(q);
  const hasSpecific = /(端口|日志|报错|迁移|docker|8080|数据库|服务|启动)/.test(q);

  // 缺少环境信息时，最多澄清一次
  if (!options.clarified && q.includes('部署') && !hasEnv && !hasSpecific) {
    return {
      type: 'clarify',
      question: '为了更准确地检索，我需要确认一下：你是在哪个环境（开发/测试/生产）部署，使用的是什么版本？',
      quickReplies: ['测试环境，v2.3', '生产环境，v2.2', '开发环境，本地'],
      workflow: [
        step('问题分类', '支持范围 · 缺少环境/版本信息', 'warn', 110),
        step('澄清', '发起一次追问，等待用户补充', 'info', 20),
      ],
    };
  }

  // 部署 / 发布
  if (/(部署|发布|环境|启动|docker|端口|服务起不来|服务重启)/.test(q)) {
    const doc = findDoc('kb1', '部署');
    if (doc && kbIds.includes('kb1')) {
      if (options.clarified && !hasEnv) {
        const citations = [citationFrom(doc, '2. 环境配置'), citationFrom(doc, '3. 服务启动')];
        return {
          type: 'weak',
          answer: '环境信息仍不明确。基于部署手册，我能确认通用检查项：确认 Docker 与 Docker Compose 版本、检查 8080/6379 端口、补齐 .env 配置、先执行数据库迁移再启动服务。测试环境与生产环境的发布流程不同，建议转人工确认。',
          citations,
          confidence: '低',
          workflow: [
            step('问题分类', '补充后仍缺少环境信息', 'warn', 110),
            step('查询改写', '保留通用部署关键词', 'done', 80),
            step('检索', `检索 ${kbs.length} 个知识库 · 命中 2 个片段`, 'done', 230),
            step('证据判断', '弱证据：缺少环境上下文', 'warn', 120),
            step('分支判断', '建议转人工，不自动建单', 'info', 30),
          ],
        };
      }

      const production = /(生产|prod)/.test(q);
      const citations = production
        ? [citationFrom(doc, '5. 生产环境发布'), citationFrom(doc, '2. 环境配置')]
        : [citationFrom(doc, '2. 环境配置'), citationFrom(doc, '3. 服务启动')];
      const answer = production
        ? '生产环境发布不能直接复用测试环境的操作。需要先在变更系统提交申请并获批，发布前完成数据库备份；发布后观察 15 分钟核心指标，错误率超过 1% 时按回滚手册恢复上一版本。具体环境变量与启动步骤可参考部署手册第 2、3 节。'
        : '在测试/开发环境部署时，建议按以下顺序检查：\n1. 确认 Docker 24+ 与 Docker Compose v2 已安装，8080、6379 端口未被占用；\n2. 在 `.env` 中补齐数据库连接、Redis 地址和模型 API Key；\n3. 先执行数据库迁移，再启动服务；\n4. 如果容器反复重启，查看 `logs/app.log` 中的第一条 ERROR。';

      return answerPayload({
        answer,
        citations,
        confidence: '高',
        workflow: [
          step('问题分类', production ? '支持范围 · 生产部署' : '支持范围 · 部署问题', 'done', 120),
          step('查询改写', '补全检索词：部署 / 环境配置 / 服务启动', 'done', 80),
          step('检索', `检索 ${kbs.length} 个知识库 · 命中 3 个片段`, 'done', 260),
          step('证据判断', '证据充分（最高相关度 0.86）', 'done', 140),
          step('回答生成', '基于引用生成回答，不补充文档外内容', 'done', 360),
        ],
      }, cacheKey);
    }
  }

  // 账号 / 权限
  if (/(账号|密码|权限|角色|登录|锁定)/.test(q)) {
    const doc = findDoc('kb1', '账号');
    if (doc && kbIds.includes('kb1')) {
      const citations = [citationFrom(doc, '1. 账号申请'), citationFrom(doc, '2. 角色与权限')];
      return answerPayload({
        answer: '账号由知识库管理员统一创建，普通用户默认只能访问被加入的知识库。一个用户可以拥有多个角色，权限取并集；知识库访问权限与全局角色分开管理。忘记密码时，在登录页点击“忘记密码”；演示环境不发送真实邮件，可联系管理员重置。',
        citations,
        confidence: '高',
        workflow: [
          step('问题分类', '支持范围 · 账号权限', 'done', 110),
          step('查询改写', '补全检索词：账号申请 / 角色权限 / 密码重置', 'done', 70),
          step('检索', `检索 ${kbs.length} 个知识库 · 命中 2 个片段`, 'done', 220),
          step('证据判断', '证据充分（最高相关度 0.83）', 'done', 130),
          step('回答生成', '基于引用生成回答', 'done', 320),
        ],
      }, cacheKey);
    }
  }

  // API
  if (/(api|密钥|token|接口|限流|错误码)/.test(q)) {
    const doc = findDoc('kb1', 'api');
    if (doc && kbIds.includes('kb1')) {
      const citations = [citationFrom(doc, '1. 获取密钥'), citationFrom(doc, '3. 限流与错误码')];
      return answerPayload({
        answer: '在“开发者设置 → API 密钥”中创建密钥，密钥只在创建时显示一次。调用时在请求头中携带 `Authorization: Bearer <token>`。普通用户默认限流 60 次/分钟，超限返回 429；常见错误码包括 401、403、404、500。',
        citations,
        confidence: '高',
        workflow: [
          step('问题分类', '支持范围 · API 接入', 'done', 105),
          step('查询改写', '补全检索词：API 密钥 / 调用 / 限流', 'done', 75),
          step('检索', `检索 ${kbs.length} 个知识库 · 命中 2 个片段`, 'done', 210),
          step('证据判断', '证据充分（最高相关度 0.84）', 'done', 120),
          step('回答生成', '基于引用生成回答', 'done', 310),
        ],
      }, cacheKey);
    }
  }

  // 数据库
  if (/(数据库|连接池|慢查询|db_pool|超时)/.test(q)) {
    if (kbIds.includes('kb2')) {
      const doc = findDoc('kb2', '数据库');
      if (doc) {
        const citations = [citationFrom(doc, '1. 排查步骤'), citationFrom(doc, '2. 连接池配置')];
        return answerPayload({
          answer: '先查看 `db_pool_active` 指标：如果持续接近连接池上限，检查慢查询和连接未释放；再确认应用服务器到数据库的网络 ACL，以及数据库最大连接数是否被占满。默认连接池大小为 20，高并发场景可调整到 50，但需同步评估数据库上限。',
          citations,
          confidence: '高',
          workflow: [
            step('问题分类', '支持范围 · 数据库故障', 'done', 115),
            step('查询改写', '补全检索词：连接池 / 慢查询 / 网络 ACL', 'done', 70),
            step('检索', `检索 ${kbs.length} 个知识库 · 命中 2 个片段`, 'done', 230),
            step('证据判断', '证据充分（最高相关度 0.81）', 'done', 130),
            step('回答生成', '基于引用生成回答', 'done', 330),
          ],
        }, cacheKey);
      }
    }
    return noEvidenceAnswer(rawQuery, '知识库中没有找到数据库相关依据', kbs);
  }

  // VPN
  if (/(vpn|认证失败)/.test(q)) {
    if (kbIds.includes('kb2')) {
      const doc = findDoc('kb2', 'vpn');
      if (doc) {
        const citations = [citationFrom(doc, '1. 无法连接'), citationFrom(doc, '2. 认证失败')];
        return answerPayload({
          answer: '建议按以下顺序排查：\n1. 确认本地网络能访问 VPN 网关的 443 端口；\n2. 客户端版本不低于 5.2，旧配置删除后重新导入；\n3. 如果提示认证失败，确认账号未被锁定、密码未过期，且同时登录设备不超过 3 台；\n4. 仍无法连接时，附上客户端版本、操作系统版本和错误截图转人工。',
          citations,
          confidence: '高',
          workflow: [
            step('问题分类', '支持范围 · VPN 故障', 'done', 112),
            step('查询改写', '补全检索词：VPN 网关 / 认证失败 / 客户端', 'done', 68),
            step('检索', `检索 ${kbs.length} 个知识库 · 命中 2 个片段`, 'done', 225),
            step('证据判断', '证据充分（最高相关度 0.87）', 'done', 125),
            step('回答生成', '基于引用生成回答', 'done', 325),
          ],
        }, cacheKey);
      }
    }
    return noEvidenceAnswer(rawQuery, '当前权限范围内没有找到 VPN 相关依据', kbs);
  }

  // 入职 / 办公设备
  if (/(入职|电脑|显示器|键盘|耳机|办公设备|工位)/.test(q)) {
    if (kbIds.includes('kb3')) {
      const doc = findDoc('kb3', '入职');
      if (doc) {
        const citations = [citationFrom(doc, '1. 入职材料'), citationFrom(doc, '2. 办公设备申请')];
        return answerPayload({
          answer: '入职当天需要准备身份证复印件、银行卡信息和一张一寸照片，并提前在 HR 系统填写个人信息、完成保密协议签署。办公电脑由 IT 在入职前统一分配；额外显示器、键盘或耳机在“设备申请”中提交，由团队负责人审批。',
          citations,
          confidence: '高',
          workflow: [
            step('问题分类', '支持范围 · 入职/设备', 'done', 108),
            step('查询改写', '补全检索词：入职材料 / 办公设备', 'done', 72),
            step('检索', `检索 ${kbs.length} 个知识库 · 命中 2 个片段`, 'done', 215),
            step('证据判断', '证据充分（最高相关度 0.82）', 'done', 122),
            step('回答生成', '基于引用生成回答', 'done', 315),
          ],
        }, cacheKey);
      }
    }
    return noEvidenceAnswer(rawQuery, '当前权限范围内没有找到入职/设备相关依据', kbs);
  }

  // K8s：只有弱证据
  if (/(k8s|kubernetes|集群)/.test(q)) {
    if (kbIds.includes('kb1')) {
      const doc = findDoc('kb1', '部署');
      if (doc) {
        return {
          type: 'weak',
          answer: '部署手册中只提到 Kubernetes 环境需要单独联系运维，没有给出完整的 K8s 部署步骤。基于现有资料，我只能确认：不要直接复用 Docker Compose 配置，集群部署需要运维提供规范。建议转人工获取完整步骤。',
          citations: [citationFrom(doc, '4. 常见问题')],
          confidence: '低',
          workflow: [
            step('问题分类', '支持范围 · Kubernetes', 'done', 110),
            step('查询改写', '补全检索词：Kubernetes / 集群 / 运维', 'done', 70),
            step('检索', `检索 ${kbs.length} 个知识库 · 命中 1 个片段`, 'done', 210),
            step('证据判断', '弱证据：未覆盖完整操作步骤', 'warn', 120),
            step('分支判断', '建议转人工，不自动建单', 'info', 30),
          ],
        };
      }
    }
    return noEvidenceAnswer(rawQuery, '当前权限范围内没有找到 Kubernetes 相关依据', kbs);
  }

  // 门禁 / 打印等：范围内但无文档
  if (/(门禁|工牌|打印机|会议室|设备申请)/.test(q)) {
    return noEvidenceAnswer(rawQuery, '知识库中没有找到相关文档', kbs);
  }

  // 兜底：按章节标题/内容做简单匹配
  const fallback = fallbackSearch(q, kbs);
  if (fallback) {
    const { doc, sec } = fallback;
    const content = sec.content || '';
    return answerPayload({
      answer: `根据《${doc.title}》的「${sec.title}」，${content}。以上内容来自文档片段，未做额外推断。`,
      citations: [citationFrom(doc, sec.title)],
      confidence: '中',
      workflow: [
        step('问题分类', '支持范围 · 文档片段匹配', 'done', 130),
        step('查询改写', '提取关键词并扩展同义词', 'done', 70),
        step('检索', `检索 ${kbs.length} 个知识库 · 命中 1 个片段`, 'done', 220),
        step('证据判断', '证据可用（相关度 0.68）', 'done', 120),
        step('回答生成', '基于单个片段回答，并提示未做额外推断', 'done', 300),
      ],
    }, cacheKey);
  }

  // 默认：支持类问题无证据 / 其他问题范围外
  const supportTerms = ['报错', '失败', '配置', '系统', '数据', '安装', '连接', '服务', '文档', '知识库', '工单', '流程', '申请', '权限', '账号', '登录', '设备', '电脑', '打印', '部署', '接口', '缓存', '检索'];
  if (supportTerms.some((term) => q.includes(term))) {
    return noEvidenceAnswer(rawQuery, '知识库中没有找到足够依据', kbs);
  }

  return {
    type: 'refusal',
    scope: 'out',
    answer: '这个问题不在内部技术支持范围内。我是知识库问答助手，主要回答产品使用、部署、账号权限和故障排查相关问题。你可以换个问法，或直接创建工单。',
    workflow: [
      step('问题分类', '范围外 · 非支持类问题', 'warn', 90),
      step('分支判断', '拒答，不创建工单', 'info', 10),
    ],
  };
}

function ensureTicket({ question, reason, citations, source, kbId, scopeKbs }) {
  const userId = state.user.id;
  const normalized = normalize(question);

  if (source === 'auto') {
    const existing = state.tickets.find((t) => (
      t.creator === userId
      && isOpenTicket(t)
      && similarQuestion(t.question, question)
    ));
    if (existing) {
      existing.updatedAt = nowStr();
      existing.status = 'pending';
      existing.unreadFor = Array.from(new Set([...existing.unreadFor, ...supportUserIds()]));
      existing.messages.push({
        id: uid('m'),
        sender: 'system',
        text: `用户再次提问（${nowTime()}）：${question}`,
        time: nowTime(),
      });
      return { ticket: existing, merged: true };
    }
  }

  const ticket = {
    id: `TK-${state.nextTicketId++}`,
    subject: question.length > 30 ? `${question.slice(0, 30)}…` : question,
    question,
    source,
    creator: userId,
    kbId: kbId || null,
    scopeKbs: scopeKbs || [],
    status: 'pending',
    createdAt: nowStr(),
    updatedAt: nowStr(),
    reason,
    unreadFor: supportUserIds(),
    citations: citations || [],
    messages: [
      {
        id: uid('m'),
        sender: 'system',
        text: source === 'auto' ? '工单已自动创建：AI 未能找到足够可靠的依据。' : '工单已由用户手动创建。',
        time: nowTime(),
      },
      { id: uid('m'), sender: userId, text: question, time: nowTime() },
    ],
  };

  state.tickets.unshift(ticket);
  return { ticket, merged: false };
}

function similarQuestion(a, b) {
  const na = normalize(a);
  const nb = normalize(b);
  if (na === nb) return true;
  const min = Math.min(na.length, nb.length);
  return min >= 10 && (na.includes(nb) || nb.includes(na));
}

function createThread() {
  const now = nowStr();
  return {
    id: uid('thread'),
    title: '新会话',
    messages: [],
    lastExchange: null,
    pendingClarification: null,
    pinned: false,
    createdAt: now,
    updatedAt: now,
  };
}

function ensureThreadsForUser(user) {
  if (!state.threadsByUser[user.id] || !state.threadsByUser[user.id].length) {
    state.threadsByUser[user.id] = [createThread()];
    state.currentThreadIds[user.id] = state.threadsByUser[user.id][0].id;
  }
  return state.threadsByUser[user.id];
}

function currentThread() {
  if (!state.user || !state.currentThreadId) return null;
  return (state.threadsByUser[state.user.id] || [])
    .find((thread) => thread.id === state.currentThreadId) || null;
}

function saveCurrentThread() {
  const thread = currentThread();
  if (!thread) return;
  thread.messages = state.qa.messages;
  thread.lastExchange = state.qa.lastExchange || null;
  thread.pendingClarification = state.qa.pendingClarification || null;
  thread.updatedAt = nowStr();
  if (thread.title === '新会话') {
    const firstUser = state.qa.messages.find((msg) => msg.role === 'user');
    if (firstUser) thread.title = shorten(firstUser.text, 22);
  }
  if (state.user) state.currentThreadIds[state.user.id] = thread.id;
  saveThreadState();
}

function deleteThread(threadId) {
  if (state.qa.processing || state.qa.streaming) {
    showToast('请等待当前回答完成，或先停止生成', 'info');
    return;
  }
  const threads = state.threadsByUser[state.user.id] || [];
  const idx = threads.findIndex((item) => item.id === threadId);
  if (idx < 0) return;
  const wasCurrent = state.currentThreadId === threadId;
  const removed = threads[idx];
  threads.splice(idx, 1);
  state.modal = null;
  state.threadMenuOpen = false;

  if (!threads.length) {
    const fresh = createThread();
    threads.push(fresh);
    state.currentThreadId = fresh.id;
    state.currentThreadIds[state.user.id] = fresh.id;
    state.qa = { messages: fresh.messages, processing: false, streaming: false, pendingClarification: null, lastExchange: null };
  } else if (wasCurrent) {
    const next = sortThreads(threads)[0];
    state.currentThreadId = next.id;
    state.currentThreadIds[state.user.id] = next.id;
    state.qa = {
      messages: next.messages,
      processing: false,
      streaming: false,
      pendingClarification: next.pendingClarification || null,
      lastExchange: next.lastExchange || null,
    };
  }
  state.qaDraft = '';
  state.scrollChat = true;
  state.restoreContentFocus = true;
  saveThreadState();
  render();
  showToast(`已删除会话「${removed.title}」`, 'info');
}

function loadThreadForUser(user) {
  ensureThreadsForUser(user);
  const threads = state.threadsByUser[user.id];
  const preferred = state.currentThreadIds[user.id];
  const thread = threads.find((item) => item.id === preferred) || sortThreads(threads)[0] || threads[0];
  state.currentThreadId = thread.id;
  state.currentThreadIds[user.id] = thread.id;
  state.qa = {
    messages: thread.messages,
    processing: false,
    streaming: false,
    pendingClarification: thread.pendingClarification || null,
    lastExchange: thread.lastExchange || null,
  };
  saveThreadState();
}

function sortThreads(threads) {
  return [...threads].sort((a, b) => (
    Number(!!b.pinned) - Number(!!a.pinned)
    || String(b.updatedAt || '').localeCompare(String(a.updatedAt || ''))
  ));
}

function renderThreadMenu() {
  const threads = sortThreads(state.threadsByUser[state.user.id] || []);
  return `<div class="thread-menu">
    <div class="thread-menu-head">最近会话</div>
    ${threads.map((thread) => {
      const active = thread.id === state.currentThreadId;
      return `<div class="thread-row ${active ? 'active' : ''} ${thread.pinned ? 'pinned' : ''}">
        <button type="button" class="thread-item ${active ? 'active' : ''}" data-action="switch-thread" data-id="${thread.id}">
          <span class="thread-item-main"><strong>${esc(thread.title)}</strong><small>${thread.pinned ? '置顶 · ' : ''}${thread.messages.length} 条消息 · ${esc(thread.updatedAt)}</small></span>
          ${active ? icon('check', 14) : ''}
        </button>
        <div class="thread-row-actions">
          <button type="button" class="thread-mini ${thread.pinned ? 'on' : ''}" data-action="pin-thread" data-id="${thread.id}" title="${thread.pinned ? '取消置顶' : '置顶会话'}">${icon('pin', 13)}</button>
          <button type="button" class="thread-mini" data-action="rename-thread" data-id="${thread.id}" title="重命名会话">${icon('edit', 13)}</button>
          <button type="button" class="thread-mini danger" data-action="delete-thread" data-id="${thread.id}" title="删除会话">${icon('trash', 13)}</button>
        </div>
      </div>`;
    }).join('')}
  </div>`;
}

function displayedAnswer(m) {
  if (!m) return '';
  if (m.streaming || m.stopped) return m.streamedText || '';
  return m.payload?.answer || '';
}

function confidenceLabel(value) {
  if (value === '高') return '依据充分';
  if (value === '中') return '依据一般';
  if (value === '低') return '依据有限';
  return value || '依据充分';
}

function finishStream(m, stopped, silent = false) {
  if (!m) return;
  if (streamTimer) {
    clearInterval(streamTimer);
    streamTimer = null;
  }
  if (streamTarget === m) streamTarget = null;
  m.streaming = false;
  m.stopped = !!stopped;
  if (state.user?.id === m.userId) state.qa.streaming = false;

  if (!m.historyId) {
    const displayedPayload = {
      ...m.payload,
      answer: m.streamedText || m.payload?.answer || '',
    };
    const entry = recordHistory({
      userId: m.userId,
      question: m.userQuestion,
      clarification: m.clarification,
      contextQuestion: m.contextQuestion,
      payload: displayedPayload,
    });
    m.historyId = entry.id;
  }

  if (state.user?.id === m.userId) saveCurrentThread();

  if (!silent && state.user?.id === m.userId) {
    state.scrollChat = true;
    render();
    scrollChat();
    if (stopped) showToast('已停止生成', 'info');
  }
}

function scrollChatIfNearBottom() {
  const el = document.getElementById('chat-scroll');
  if (!el) return;
  const distance = el.scrollHeight - el.scrollTop - el.clientHeight;
  if (distance < 120) el.scrollTop = el.scrollHeight;
}

function beginStream(m) {
  if (streamTimer) {
    clearInterval(streamTimer);
    streamTimer = null;
  }
  streamTarget = m;
  m.streaming = true;
  m.stopped = false;
  m.streamedText = '';
  m.fullText = m.payload?.answer || '';
  state.qa.streaming = true;
  state.scrollChat = true;
  render();
  scrollChat();

  if (!m.fullText) {
    finishStream(m, false);
    return;
  }

  streamTimer = setInterval(() => {
    if (!m.streaming || streamTarget !== m) return;
    const nextLength = Math.min(m.fullText.length, (m.streamedText || '').length + 3);
    m.streamedText = m.fullText.slice(0, nextLength);

    // 只更新当前流式回答的文本节点，避免每 32ms 重建整个页面导致白屏/卡顿
    if (state.user?.id === m.userId) {
      const textEl = document.getElementById(`stream-text-${m.id}`);
      if (textEl) {
        textEl.innerHTML = m.streamedText
          ? richText(m.streamedText)
          : '<p class="stream-placeholder">正在整理回答与引用…</p>';
        scrollChatIfNearBottom();
      }
    }

    if (nextLength >= m.fullText.length) {
      finishStream(m, false);
    }
  }, 32);
}

function stopActiveStream(silent = false) {
  if (!streamTarget || !streamTarget.streaming) return;
  const m = streamTarget;
  finishStream(m, true, silent);
}

function regenerateAnswer(msgId) {
  const msg = state.qa.messages.find((m) => m.id === msgId);
  if (!msg || msg.role !== 'assistant') return;
  if (state.qa.streaming) {
    showToast('请先停止当前生成', 'info');
    return;
  }
  if (!msg.resolvedQuery) return;

  if (msg.feedbackId) {
    state.feedbacks = state.feedbacks.filter((f) => f.id !== msg.feedbackId);
  }
  msg.feedback = null;
  msg.feedbackId = null;
  msg.feedbackReason = '';

  if (msg.historyId) {
    state.history = state.history.filter((h) => h.id !== msg.historyId);
    saveHistory();
  }
  msg.historyId = null;

  const payload = resolveAnswer(msg.resolvedQuery, {
    clarified: !!msg.wasClarified,
    clarificationReply: msg.clarificationReply || '',
  });

  if (payload.type !== 'answer' && payload.type !== 'weak') {
    msg.payload = payload;
    msg.streaming = false;
    msg.stopped = false;
    saveCurrentThread();
    render();
    showToast('重新生成未得到可回答结果', 'info');
    return;
  }

  if (msg.contextUsed) {
    payload.contextUsed = true;
    payload.contextQuestion = msg.contextQuestion;
    payload.workflow = [
      step('上下文补全', `参考上一问：${shorten(msg.contextQuestion, 40)}`, 'done', 30),
      ...(payload.workflow || []),
    ];
  }

  msg.payload = payload;
  msg.fullText = payload.answer || '';
  msg.streamedText = '';
  msg.stopped = false;

  if (state.qa.messages[state.qa.messages.length - 1] === msg) {
    state.qa.lastExchange = {
      question: msg.rawQuestion || '',
      topicQuestion: msg.topicQuestion || msg.rawQuestion || '',
      payload,
    };
  }

  beginStream(msg);
  showToast('正在重新生成回答', 'info');
}

function recordHistory({ userId, question, clarification, contextQuestion, payload }) {
  const citations = payload.citations || [];
  const scopeKbs = payload.ticket?.scopeKbs || [];
  const kbNames = Array.from(new Set([
    ...citations.map((c) => c.kbName),
    ...scopeKbs,
  ].filter(Boolean)));
  const entry = {
    id: uid('hist'),
    userId,
    question,
    clarification: clarification || '',
    contextQuestion: contextQuestion || '',
    answer: payload.answer || '',
    type: payload.type === 'refusal'
      ? `refusal:${payload.scope || 'unknown'}`
      : (payload.type || 'answer'),
    citations,
    workflow: payload.workflow || [],
    ticketId: payload.ticket?.id || '',
    feedback: null,
    feedbackReason: '',
    kbNames,
    createdAt: nowStr(),
  };
  state.history.unshift(entry);
  saveHistory();
  return entry;
}

function skipClarification() {
  const pending = state.qa.pendingClarification;
  if (!pending || !state.user || state.qa.processing || state.qa.streaming) return;
  const original = pending.originalQuery;
  const idx = [...state.qa.messages].reverse().findIndex((msg) => msg.payload?.type === 'clarify');
  if (idx >= 0) state.qa.messages.splice(state.qa.messages.length - 1 - idx, 1);
  state.qa.pendingClarification = null;
  const payload = resolveAnswer(original, { clarified: false });
  if (payload.type === 'clarify') {
    payload.type = 'weak';
    payload.confidence = '低';
    payload.answer = '已跳过澄清。由于仍缺少关键信息，我无法给出完整操作步骤。建议补充环境或版本，或转人工进一步确认。';
    payload.workflow = payload.workflow || [];
  }
  const assistantMsg = {
    id: uid('m'),
    role: 'assistant',
    time: nowTime(),
    payload,
    userId: state.user.id,
    resolvedQuery: original,
    wasClarified: false,
    clarificationReply: '',
    userQuestion: original,
    clarification: '',
    contextQuestion: '',
    contextUsed: false,
    topicQuestion: original,
    rawQuestion: original,
    skippedClarification: true,
  };
  state.qa.messages.push(assistantMsg);
  const entry = recordHistory({
    userId: state.user.id,
    question: original,
    clarification: '用户跳过澄清',
    contextQuestion: '',
    payload,
  });
  assistantMsg.historyId = entry.id;
  state.qa.lastExchange = { question: original, topicQuestion: original, payload };
  saveCurrentThread();
  state.scrollChat = true;
  render();
  showToast('已跳过澄清，按原问题继续检索', 'info');
}

function askQuestion(text) {
  const raw = String(text || '').trim();
  if (!raw || state.qa.processing || state.qa.streaming || !state.user) return;

  const pending = state.qa.pendingClarification;
  const lastExchange = state.qa.lastExchange;
  const contextTopic = lastExchange?.topicQuestion || lastExchange?.question || '';
  const askUserId = state.user.id;
  state.qaDraft = '';
  const lowerRaw = raw.toLowerCase();
  const topicKeywords = ['数据库', 'vpn', 'api', '账号', '密码', '密钥', '入职', '电脑', 'k8s', 'kubernetes', '门禁', '打印机'];
  const standaloneTerms = ['你好', '您好', 'hi', 'hello', '嗨', '在吗', '天气', '午饭', '午餐', '吃什么', '股票', '电影', '闲聊', '你是谁', '报销', '工资', '招聘'];
  const hasNewTopic = topicKeywords.some((k) => lowerRaw.includes(k));
  const followUpShape = /^(那|那么|这个|那个|它|再|还有|如果|要是|换成|改成|继续|然后)/.test(raw) || raw.length <= 6;
  const useContext = !!lastExchange
    && !pending
    && followUpShape
    && !hasNewTopic
    && !standaloneTerms.some((term) => lowerRaw.includes(term));

  state.qa.messages.push({ id: uid('m'), role: 'user', text: raw, time: nowTime() });
  saveCurrentThread();
  state.qa.processing = true;
  state.qa.pendingClarification = null;
  state.scrollChat = true;
  render();
  scrollChat();

  const combined = pending
    ? `${pending.originalQuery} ${raw}`
    : (useContext ? `${contextTopic} ${raw}` : raw);

  setTimeout(() => {
    if (!state.user || state.user.id !== askUserId) {
      state.qa.processing = false;
      return;
    }

    const payload = resolveAnswer(combined, {
      clarified: !!pending,
      clarificationReply: raw,
    });

    if (useContext) {
      payload.contextUsed = true;
      payload.contextQuestion = contextTopic;
      payload.workflow = [
        step('上下文补全', `参考上一问：${shorten(contextTopic, 40)}`, 'done', 30),
        ...(payload.workflow || []),
      ];
    }

    state.qa.processing = false;
    state.qa.streaming = false;
    const effectiveTopic = pending
      ? pending.originalQuery
      : (useContext ? contextTopic : raw);
    const assistantMsg = {
      id: uid('m'),
      role: 'assistant',
      time: nowTime(),
      payload,
      userId: askUserId,
      resolvedQuery: combined,
      wasClarified: !!pending,
      clarificationReply: raw,
      userQuestion: pending ? pending.originalQuery : raw,
      clarification: pending ? raw : '',
      contextQuestion: useContext ? contextTopic : '',
      contextUsed: useContext,
      topicQuestion: effectiveTopic,
      rawQuestion: raw,
    };

    state.qa.messages.push(assistantMsg);

    if (payload.type === 'clarify') {
      state.qa.pendingClarification = {
        originalQuery: pending ? pending.originalQuery : raw,
        question: payload.question,
      };
      saveCurrentThread();
      state.scrollChat = true;
      render();
      scrollChat();
      return;
    }

    if (payload.type === 'refusal') {
      const historyEntry = recordHistory({
        userId: askUserId,
        question: assistantMsg.userQuestion,
        clarification: assistantMsg.clarification,
        contextQuestion: assistantMsg.contextQuestion,
        payload,
      });
      assistantMsg.historyId = historyEntry.id;

      state.qa.lastExchange = payload.scope === 'out'
        ? null
        : {
          question: raw,
          topicQuestion: effectiveTopic,
          payload,
        };
      saveCurrentThread();

      state.scrollChat = true;
      render();
      scrollChat();

      if (payload.ticket) {
        showToast(
          payload.merged
            ? `相似问题已合并到工单 ${payload.ticket.id}`
            : `已自动创建工单 ${payload.ticket.id}`,
          'info',
        );
      }
      return;
    }

    state.qa.lastExchange = {
      question: raw,
      topicQuestion: effectiveTopic,
      payload,
    };
    beginStream(assistantMsg);
  }, 700 + Math.random() * 350);
}

function precedingUserQuestion(msg) {
  const idx = state.qa.messages.indexOf(msg);
  for (let i = idx - 1; i >= 0; i -= 1) {
    if (state.qa.messages[i].role === 'user') return state.qa.messages[i].text;
  }
  return '';
}

function findFeedbackForMessage(msg, question) {
  if (!msg) return null;
  if (msg.feedbackId) {
    const byId = state.feedbacks.find((f) => f.id === msg.feedbackId);
    if (byId) return byId;
  }
  if (!msg.feedback) return null;
  return state.feedbacks.find((f) => (
    f.userId === state.user.id
    && f.question === question
    && f.type === msg.feedback
  )) || null;
}

function cancelFeedback(msgId) {
  const msg = state.qa.messages.find((m) => m.id === msgId);
  if (!msg || !msg.feedback) return;

  const question = precedingUserQuestion(msg) || '（未记录问题）';
  const existing = findFeedbackForMessage(msg, question);
  if (existing) {
    state.feedbacks = state.feedbacks.filter((f) => f.id !== existing.id);
  }

  msg.feedback = null;
  msg.feedbackId = null;
  msg.feedbackReason = '';
  const historyEntry = state.history.find((h) => h.id === msg.historyId);
  if (historyEntry) {
    historyEntry.feedback = null;
    historyEntry.feedbackReason = '';
    saveHistory();
  }
  saveCurrentThread();
  state.modal = null;
  render();
  showToast('已取消反馈，可重新选择', 'info');
}

function submitFeedback(msgId, type, reason) {
  const msg = state.qa.messages.find((m) => m.id === msgId);
  if (!msg) return;

  // 同一按钮再次点击视为取消
  if (msg.feedback === type && !reason) {
    cancelFeedback(msgId);
    return;
  }

  const question = precedingUserQuestion(msg) || '（未记录问题）';
  const citations = msg.payload?.citations || [];
  const answer = (msg.payload?.answer || '').slice(0, 140);
  const kbName = citations[0]?.kbName || '';
  const existing = findFeedbackForMessage(msg, question);
  const isSwitch = !!existing && existing.type !== type;

  if (existing) {
    existing.type = type;
    existing.reason = reason || '';
    existing.question = question;
    existing.answer = answer;
    existing.kbName = kbName;
    existing.citations = citations;
    existing.createdAt = nowStr();
    msg.feedbackId = existing.id;
  } else {
    const record = {
      id: `FB-${state.nextFeedbackId++}`,
      userId: state.user.id,
      type,
      reason: reason || '',
      question,
      answer,
      answerType: msg.payload?.type || 'answer',
      kbName,
      citations,
      createdAt: nowStr(),
    };
    state.feedbacks.unshift(record);
    msg.feedbackId = record.id;
  }

  msg.feedback = type;
  msg.feedbackReason = reason || '';
  const historyEntry = state.history.find((h) => h.id === msg.historyId);
  if (historyEntry) {
    historyEntry.feedback = type;
    historyEntry.feedbackReason = reason || '';
    saveHistory();
  }
  saveCurrentThread();
  state.modal = null;
  render();

  if (isSwitch) {
    showToast(type === 'up' ? '已改为“有帮助”' : '已改为“没帮助”', 'info');
  } else if (existing) {
    showToast('反馈已更新', 'info');
  } else {
    showToast(
      type === 'up'
        ? '感谢反馈'
        : (canViewFeedback() ? '反馈已记录，可在反馈洞察中查看' : '反馈已记录，感谢你的反馈'),
    );
  }
}

/* ------------------------------
   16. 文档操作
   ------------------------------ */

function genericSections(title) {
  return [
    {
      title: '1. 概述',
      page: 1,
      content: `《${title}》已成功解析。本文档用于演示文档处理流水线，当前版本为 v1.0。`,
    },
    {
      title: '2. 操作步骤',
      page: 2,
      content: `根据《${title}》的说明，先确认环境依赖，再按步骤执行；如遇错误，请记录错误码并联系支持。`,
    },
    {
      title: '3. 常见问题',
      page: 3,
      content: `《${title}》中列出的常见问题包括环境不一致、权限不足和配置遗漏。建议先核对配置，再重试。`,
    },
  ];
}

function refreshDocsIfVisible() {
  if (state.view === 'docs' || state.drawer?.type === 'doc') render();
}

function uploadTargetKb() {
  const kbs = adminKbs();
  if (!kbs.length) return null;
  const select = document.getElementById('upload-kb');
  const selectedId = select?.value || (state.docsFilter.kb !== 'all' ? state.docsFilter.kb : '');
  return kbs.find((kb) => kb.id === selectedId) || kbs[0];
}

function createUploadItem(doc, fileName, kb) {
  return {
    id: uid('q'),
    docId: doc.id,
    name: fileName,
    sizeText: doc.size,
    kbName: kb.name,
    status: 'queued',
    progress: 4,
  };
}

function updateUploadProgress(item) {
  const bar = document.getElementById(`upload-progress-${item.id}`);
  if (bar) bar.style.width = `${item.progress}%`;
  const text = document.getElementById(`upload-progress-text-${item.id}`);
  if (text) text.textContent = `${item.progress}%`;
}

function startUploadPipeline(doc, fileName, item, customSections = null) {
  item.status = 'queued';
  item.progress = 4;
  let tick = null;

  setTimeout(() => {
    const current = state.docs.find((d) => d.id === doc.id);
    if (!current) {
      item.status = 'failed';
      updateUploadProgress(item);
      return;
    }
    current.status = 'parsing';
    current.updatedAt = nowStr();
    item.status = 'parsing';
    item.progress = 12;
    updateUploadProgress(item);
    refreshDocsIfVisible();

    tick = setInterval(() => {
      if (item.status !== 'parsing') return;
      item.progress = Math.min(90, item.progress + 7);
      updateUploadProgress(item);
    }, 260);

    setTimeout(() => {
      if (tick) clearInterval(tick);
      const done = state.docs.find((d) => d.id === doc.id);
      if (!done) {
        item.status = 'failed';
        return;
      }
      item.progress = 100;
      if (/fail|失败/i.test(fileName)) {
        done.status = 'failed';
        done.error = '模拟解析失败：文本层缺失，OCR 置信度低于阈值。';
        item.status = 'failed';
        showToast(`解析失败：${done.title}`, 'error');
      } else {
        done.status = 'success';
        done.sections = customSections || genericSections(done.title);
        item.status = 'success';
        showToast(`解析完成：${done.title}`);
      }
      done.updatedAt = nowStr();
      updateUploadProgress(item);
      refreshDocsIfVisible();
    }, 2300);
  }, 500);
}

function estimatePageCount(file, ext) {
  if (file.size <= 0) return 1;
  const perPage = ext === 'pdf' ? 80 * 1024 : ext === 'docx' ? 55 * 1024 : 40 * 1024;
  return Math.max(1, Math.ceil(file.size / perPage));
}

function handleUploads(files, forcedKb = null) {
  const list = Array.from(files || []);
  if (!list.length) return;
  const targetKb = forcedKb || uploadTargetKb();
  if (!targetKb) {
    showToast('没有可管理的知识库', 'error');
    return;
  }

  const created = [];
  let skipped = 0;

  list.forEach((file) => {
    const ext = (file.name.split('.').pop() || '').toLowerCase();
    if (ext === 'doc') {
      showToast(`${file.name}：第一版暂不支持老式 .doc，请另存为 .docx`, 'error');
      skipped += 1;
      return;
    }
    if (!['pdf', 'md', 'docx'].includes(ext)) {
      showToast(`${file.name}：仅支持 PDF / DOCX / MD`, 'error');
      skipped += 1;
      return;
    }
    if (file.size > 50 * 1024 * 1024) {
      showToast(`${file.name}：文件超过 50MB 限制`, 'error');
      skipped += 1;
      return;
    }
    const estimatedPages = estimatePageCount(file, ext);
    if (estimatedPages > 300) {
      showToast(`${file.name}：估算 ${estimatedPages} 页，超过 300 页限制`, 'error');
      skipped += 1;
      return;
    }

    const title = file.name.replace(/\.[^.]+$/, '');
    const hash = mockHash(`${file.name}:${file.size}`);
    if (state.docs.some((d) => d.kbId === targetKb.id && d.hash === hash)) {
      showToast(`${file.name}：检测到相同文件哈希，该知识库中已存在`, 'warning');
      skipped += 1;
      return;
    }

    const doc = {
      id: uid('doc'),
      kbId: targetKb.id,
      title,
      type: ext.toUpperCase(),
      version: 'v1.0',
      size: formatSize(file.size),
      pages: estimatedPages,
      hash,
      status: 'pending',
      updatedAt: nowStr(),
      owner: state.user.id,
      error: null,
      sections: [],
    };
    state.docs.unshift(doc);
    const item = createUploadItem(doc, file.name, targetKb);
    state.uploadQueue.unshift(item);
    created.push({ doc, file, item });
  });

  if (!created.length) return;

  state.answerCache.clear();
  state.docsFilter.kb = targetKb.id;
  state.docsFilter.status = 'all';
  state.docsFilter.q = '';
  render();
  showToast(created.length === 1 ? `已加入上传队列：${created[0].doc.title}` : `已加入 ${created.length} 个文件，正在解析${skipped ? `（${skipped} 个被跳过）` : ''}`, 'info');
  created.forEach(({ doc, file, item }) => startUploadPipeline(doc, file.name, item));
}

function handleUpload(file) {
  handleUploads([file]);
}

function simulateUpload() {
  const targetKb = uploadTargetKb();
  if (!targetKb) {
    showToast('没有可管理的知识库', 'error');
    return;
  }

  if (state.docs.some((d) => d.kbId === targetKb.id && d.title === '实验手册：缓存与检索优化')) {
    showToast('示例文档已存在，可直接提问“缓存键怎么设计”', 'info');
    return;
  }

  const doc = {
    id: uid('doc'),
    kbId: targetKb.id,
    title: '实验手册：缓存与检索优化',
    type: 'MD',
    version: 'v1.0',
    size: '38 KB',
    pages: null,
    hash: mockHash(`sample:${Date.now()}`),
    status: 'pending',
    updatedAt: nowStr(),
    owner: state.user.id,
    error: null,
    sections: [],
  };

  state.docs.unshift(doc);
  const item = createUploadItem(doc, '实验手册：缓存与检索优化.md', targetKb);
  state.uploadQueue.unshift(item);
  state.answerCache.clear();
  state.docsFilter.kb = targetKb.id;
  state.docsFilter.status = 'all';
  state.docsFilter.q = '';
  render();
  showToast('已加入上传队列：实验手册：缓存与检索优化', 'info');

  startUploadPipeline(doc, '实验手册：缓存与检索优化.md', item, [
    {
      title: '1. 缓存键设计',
      page: 1,
      content: '缓存键由归一化问题与用户可访问知识库集合组成，确保不同权限的用户不会命中彼此的缓存。文档更新后按知识库失效。',
    },
    {
      title: '2. 检索优化',
      page: 2,
      content: '先做问题改写，再使用向量与关键词混合检索；对低置信结果不做自由生成，而是拒答或转人工。',
    },
    {
      title: '3. 工单触发',
      page: 3,
      content: '范围内完全无证据时自动建单；同一用户 24 小时内相似问题合并到未关闭工单。',
    },
  ]);
}

function handleDocAction(op, id) {
  if (op === 'reindex' || op === 'retry') {
    reindexDoc(id, op === 'retry');
    return;
  }
  if (op === 'replace') {
    state.modal = { type: 'replace-doc', docId: id };
    render();
    return;
  }
  if (op === 'delete') {
    const doc = state.docs.find((d) => d.id === id);
    if (!doc) return;
    state.modal = { type: 'confirm-delete-doc', docId: id, docTitle: doc.title };
    render();
  }
}

function reindexDoc(id, isRetry = false) {
  const doc = state.docs.find((d) => d.id === id);
  if (!doc) return;
  const queueItem = state.uploadQueue.find((item) => item.docId === id);

  doc.status = 'parsing';
  doc.error = null;
  doc.updatedAt = nowStr();
  if (queueItem) {
    queueItem.status = 'parsing';
    queueItem.progress = 10;
  }
  state.answerCache.clear();
  render();
  showToast(isRetry ? '已重新触发解析' : '正在重新索引，相关缓存已失效', 'info');

  setTimeout(() => {
    const current = state.docs.find((d) => d.id === id);
    if (!current) return;
    current.status = 'success';
    if (!current.sections?.length) current.sections = genericSections(current.title);
    if (queueItem) {
      queueItem.status = 'success';
      queueItem.progress = 100;
    }
    showToast(isRetry ? '重试成功，文档已就绪' : '重新索引完成');
    refreshDocsIfVisible();
  }, 1800);
}

function replaceDoc(id, version) {
  const doc = state.docs.find((d) => d.id === id);
  if (!doc) return;
  const queueItem = state.uploadQueue.find((item) => item.docId === id);

  doc.version = version || doc.version;
  doc.status = 'parsing';
  doc.error = null;
  doc.updatedAt = nowStr();
  if (queueItem) {
    queueItem.status = 'parsing';
    queueItem.progress = 10;
  }
  state.answerCache.clear();
  state.modal = null;
  render();
  showToast('文档替换中，相关缓存已失效', 'info');

  setTimeout(() => {
    const current = state.docs.find((d) => d.id === id);
    if (!current) return;
    current.status = 'success';
    if (!current.sections?.length) current.sections = genericSections(current.title);
    if (queueItem) {
      queueItem.status = 'success';
      queueItem.progress = 100;
    }
    showToast('文档替换完成，历史引用保留旧版快照');
    refreshDocsIfVisible();
  }, 1600);
}

function deleteDoc(id) {
  const doc = state.docs.find((d) => d.id === id);
  if (!doc) return;

  state.docs = state.docs.filter((d) => d.id !== id);
  state.uploadQueue = state.uploadQueue.filter((item) => item.docId !== id);
  state.answerCache.clear();
  state.modal = null;
  if (state.drawer?.type === 'doc' && state.drawer.id === id) state.drawer = null;
  render();
  showToast('文档已删除，历史引用保留快照', 'info');
}

/* ------------------------------
   17. 工单操作
   ------------------------------ */

function openTicket(id) {
  if (!id) return;
  const ticket = state.tickets.find((t) => t.id === id);
  if (!ticket) return;
  if (!canViewAllTickets() && ticket.creator !== state.user.id) return;

  ticket.unreadFor = ticket.unreadFor.filter((uidValue) => uidValue !== state.user.id);
  state.ticketMode = 'reply';
  state.ticketDraft = '';
  state.notificationsOpen = false;
  state.threadMenuOpen = false;
  state.drawer = { type: 'ticket', id };
  render();
}

function openDoc(id) {
  const doc = state.docs.find((d) => d.id === id);
  if (!doc) return;
  state.drawer = { type: 'doc', id };
  render();
}

function sendTicketReply(ticketId, text, asUser) {
  const ticket = state.tickets.find((t) => t.id === ticketId);
  if (!ticket || !isOpenTicket(ticket) || !text) return;
  if (!asUser && !canReplyTicket()) return;
  if (asUser && ticket.creator !== state.user.id) return;

  ticket.messages.push({
    id: uid('m'),
    sender: state.user.id,
    text,
    time: nowTime(),
  });
  ticket.updatedAt = nowStr();

  if (asUser) {
    if (ticket.status === 'replied') ticket.status = 'pending';
    ticket.unreadFor = Array.from(new Set([...ticket.unreadFor, ...supportUserIds()]));
  } else {
    ticket.status = 'replied';
    ticket.unreadFor = Array.from(new Set([...ticket.unreadFor, ticket.creator]));
  }

  state.ticketDraft = '';
  render();
  showToast(asUser ? '补充说明已发送' : '回复已发送');
}

function sendTicketNote(ticketId, text) {
  const ticket = state.tickets.find((t) => t.id === ticketId);
  if (!ticket || !isOpenTicket(ticket) || !text || !canReplyTicket()) return;

  ticket.messages.push({
    id: uid('m'),
    sender: state.user.id,
    text,
    time: nowTime(),
    internal: true,
  });
  ticket.updatedAt = nowStr();
  state.ticketDraft = '';
  render();
  showToast('内部备注已保存', 'info');
}

function closeTicket(id) {
  const ticket = state.tickets.find((t) => t.id === id);
  if (!ticket || !isOpenTicket(ticket) || !canReplyTicket()) return;

  ticket.status = 'closed';
  ticket.updatedAt = nowStr();
  ticket.unreadFor = Array.from(new Set([...ticket.unreadFor, ticket.creator]));
  ticket.messages.push({
    id: uid('m'),
    sender: 'system',
    text: '工单已关闭。',
    time: nowTime(),
  });

  state.ticketDraft = '';
  state.modal = null;
  render();
  showToast('工单已关闭');
}

function cancelTicket(id) {
  const ticket = state.tickets.find((t) => t.id === id);
  if (!ticket) return;
  if (ticket.creator !== state.user.id) return;
  if (!isOpenTicket(ticket)) return;

  ticket.status = 'cancelled';
  ticket.updatedAt = nowStr();
  ticket.unreadFor = Array.from(new Set([...ticket.unreadFor, ...supportUserIds()]));
  ticket.messages.push({
    id: uid('m'),
    sender: 'system',
    text: '用户已取消工单。',
    time: nowTime(),
  });

  state.ticketDraft = '';
  state.modal = null;
  render();
  showToast('工单已取消');
}

/* ------------------------------
   18. 引用 / 反馈 / 导航操作
   ------------------------------ */

function findCitation(docId, section, version) {
  const pools = [
    ...state.qa.messages.map((m) => m.payload?.citations || []),
    ...state.tickets.map((t) => t.citations || []),
    ...state.feedbacks.map((f) => f.citations || []),
    ...state.history.map((h) => h.citations || []),
  ];
  const found = pools.flat().find((c) => (
    c.docId === docId && c.section === section && c.version === version
  ));
  if (found) return found;
  const doc = state.docs.find((d) => d.id === docId);
  if (!doc) return null;
  return citationFrom(doc, section);
}

function openCitation(docId, section, version) {
  const citation = findCitation(docId, section, version);
  if (!citation) return;
  state.modal = null;
  state.drawer = { type: 'citation', citation };
  render();
}

function questionForMessage(msgId) {
  const idx = state.qa.messages.findIndex((m) => m.id === msgId);
  if (idx < 0) return getComposerText();
  for (let i = idx - 1; i >= 0; i -= 1) {
    if (state.qa.messages[i].role === 'user') return state.qa.messages[i].text;
  }
  return getComposerText();
}

function getComposerText() {
  const input = document.getElementById('qa-input');
  return input ? input.value.trim() : '';
}

function loginAs(userId, silent = false) {
  const user = getUserById(userId) || state.users[0];

  if (state.user) {
    stopActiveStream(true);
    state.qa.processing = false;
    saveCurrentThread();
  }

  state.user = user;
  state.selectedLoginUser = user.id;
  state.view = state.prefs.defaultView === 'qa' ? 'qa' : 'home';
  loadThreadForUser(user);
  state.qaDraft = '';
  state.scrollChat = state.qa.messages.length > 0;
  state.userMenuOpen = false;
  state.notificationsOpen = false;
  state.threadMenuOpen = false;
  state.ticketMode = 'reply';
  state.ticketDraft = '';
  state.sidebarOpen = false;
  state.drawer = null;
  state.modal = null;
  state.scrollTop = true;
  render();
  if (!silent) showToast(`已以 ${user.name} 的身份进入工作台`);
}

function switchUser(userId) {
  const user = getUserById(userId);
  if (!user) return;
  if (state.qa.processing || state.qa.streaming) {
    state.userMenuOpen = false;
    render();
    showToast('请等待当前回答完成，或先停止生成后再切换身份', 'info');
    return;
  }
  loginAs(userId, true);
  showToast(`已切换为 ${user.name}（${user.roleLabel}）`);
}

function logout() {
  if (state.user) {
    stopActiveStream(true);
    state.qa.processing = false;
    saveCurrentThread();
  }
  state.user = null;
  state.loginStage = 'landing';
  state.view = 'qa';
  state.qa = { messages: [], processing: false, streaming: false, pendingClarification: null, lastExchange: null };
  state.qaDraft = '';
  state.userMenuOpen = false;
  state.notificationsOpen = false;
  state.threadMenuOpen = false;
  state.ticketMode = 'reply';
  state.ticketDraft = '';
  state.sidebarOpen = false;
  state.drawer = null;
  state.modal = null;
  render();
}

function resetDemo() {
  stopActiveStream(true);
  state.users = clone(DEMO_USERS);
  state.nextUserId = 7;
  if (state.user) {
    state.user = state.users.find((u) => u.id === state.user.id) || state.users[0];
    state.selectedLoginUser = state.user.id;
  }
  state.kbs = clone(SEED_KBS);
  state.docs = clone(SEED_DOCS);
  state.tickets = clone(SEED_TICKETS);
  state.feedbacks = clone(SEED_FEEDBACKS);
  state.history = clone(SEED_HISTORY);
  state.nextTicketId = 1045;
  state.nextFeedbackId = 1006;
  state.answerCache.clear();
  state.uploadQueue = [];
  state.recycleBin = [];
  state.kbTab = 'active';
  state.threadsByUser = {};
  state.currentThreadIds = {};
  state.currentThreadId = null;
  state.qa = { messages: [], processing: false, streaming: false, pendingClarification: null, lastExchange: null };
  state.qaDraft = '';
  state.docsFilter = { kb: 'all', status: 'all', q: '' };
  state.ticketFilter = { status: 'all', source: 'all', creator: 'all', q: '', sort: 'updated', kb: 'all' };
  state.feedbackFilter = { type: 'all', q: '', from: '', to: '', answerType: 'all', reason: 'all' };
  state.accountFilter = { q: '' };
  state.historyFilter = { q: '', from: '', to: '', scope: 'mine', userId: 'all' };
  state.ticketMode = 'reply';
  state.ticketDraft = '';
  saveHistory();
  state.drawer = null;
  state.modal = null;
  state.view = 'home';
  state.userMenuOpen = false;
  state.notificationsOpen = false;
  state.threadMenuOpen = false;
  state.sidebarOpen = false;
  state.scrollTop = true;
  if (state.user) loadThreadForUser(state.user);
  render();
  showToast('演示数据已重置', 'info');
}

/* ------------------------------
   19. 事件处理
   ------------------------------ */

function handleAction(action, el, event) {
  switch (action) {
    case 'select-login-user':
      state.selectedLoginUser = el.dataset.user;
      render();
      break;
    case 'enter-login':
      state.loginStage = 'form';
      render();
      break;
    case 'back-to-landing':
      state.loginStage = 'landing';
      render();
      break;
    case 'nav':
      state.view = el.dataset.view;
      state.sidebarOpen = false;
      state.userMenuOpen = false;
      state.notificationsOpen = false;
      state.threadMenuOpen = false;
      state.scrollTop = true;
      if (state.view === 'qa') state.scrollChat = true;
      render();
      break;
    case 'toggle-sidebar':
      state.sidebarOpen = !state.sidebarOpen;
      state.notificationsOpen = false;
      render();
      break;
    case 'toggle-user-menu':
      state.userMenuOpen = !state.userMenuOpen;
      state.notificationsOpen = false;
      state.threadMenuOpen = false;
      render();
      break;
    case 'open-search':
      state.userMenuOpen = false;
      state.notificationsOpen = false;
      state.threadMenuOpen = false;
      state.modal = { type: 'search', mode: 'ask', q: '' };
      state.paletteIndex = -1;
      render();
      setTimeout(() => document.getElementById('search-input')?.focus(), 0);
      break;
    case 'search-mode':
      if (state.modal?.type !== 'search') break;
      state.modal = { ...state.modal, mode: el.dataset.mode };
      state.paletteIndex = -1;
      render();
      setTimeout(() => document.getElementById('search-input')?.focus(), 0);
      break;
    case 'palette-ask': {
      const question = el.dataset.question;
      if (!question) break;
      if (state.qa.processing || state.qa.streaming) {
        showToast('当前回答仍在生成，请稍候再试', 'info');
        break;
      }
      state.modal = null;
      state.view = 'qa';
      state.scrollTop = true;
      render();
      askQuestion(question);
      break;
    }
    case 'open-search-doc': {
      const doc = state.docs.find((d) => d.id === el.dataset.doc);
      if (!doc) break;
      state.modal = null;
      state.drawer = { type: 'citation', citation: citationFrom(doc, el.dataset.section) };
      render();
      break;
    }
    case 'ask-search-doc': {
      const doc = state.docs.find((d) => d.id === el.dataset.doc);
      if (!doc) break;
      state.qaDraft = `关于《${doc.title}》的「${el.dataset.section}」，我想了解：`;
      state.modal = null;
      state.view = 'qa';
      state.scrollTop = true;
      render();
      setTimeout(() => {
        const input = document.getElementById('qa-input');
        if (input) {
          input.focus();
          input.style.height = 'auto';
          input.style.height = `${Math.min(input.scrollHeight, 140)}px`;
        }
      }, 0);
      break;
    }
    case 'toggle-notifications':
      state.notificationsOpen = !state.notificationsOpen;
      state.userMenuOpen = false;
      state.threadMenuOpen = false;
      render();
      break;
    case 'mark-notifications-read':
      state.tickets.forEach((t) => {
        if (t.unreadFor.includes(state.user.id)) {
          t.unreadFor = t.unreadFor.filter((id) => id !== state.user.id);
        }
      });
      render();
      showToast('通知已全部标记为已读', 'info');
      break;
    case 'open-notification':
      state.notificationsOpen = false;
      openTicket(el.dataset.id);
      break;
    case 'notifications-all-tickets':
      state.notificationsOpen = false;
      state.view = 'tickets';
      state.scrollTop = true;
      render();
      break;
    case 'toggle-threads':
      state.threadMenuOpen = !state.threadMenuOpen;
      state.userMenuOpen = false;
      state.notificationsOpen = false;
      render();
      break;
    case 'new-thread': {
      if (state.qa.processing || state.qa.streaming) {
        showToast('请等待当前回答完成，或先停止生成', 'info');
        break;
      }
      stopActiveStream(true);
      saveCurrentThread();
      ensureThreadsForUser(state.user);
      const current = currentThread();
      if (current && current.messages.length === 0) {
        current.lastExchange = null;
        current.pendingClarification = null;
        state.qa = { messages: current.messages, processing: false, streaming: false, pendingClarification: null, lastExchange: null };
        state.qaDraft = '';
        state.threadMenuOpen = false;
        state.scrollChat = true;
        saveThreadState();
        render();
        break;
      }
      const thread = createThread();
      state.threadsByUser[state.user.id].unshift(thread);
      state.currentThreadId = thread.id;
      state.currentThreadIds[state.user.id] = thread.id;
      state.qa = { messages: thread.messages, processing: false, streaming: false, pendingClarification: null, lastExchange: null };
      state.qaDraft = '';
      state.threadMenuOpen = false;
      state.scrollChat = true;
      saveThreadState();
      render();
      setTimeout(() => document.getElementById('qa-input')?.focus(), 0);
      break;
    }
    case 'pin-thread': {
      const threads = state.threadsByUser[state.user.id] || [];
      const thread = threads.find((item) => item.id === el.dataset.id);
      if (!thread) break;
      thread.pinned = !thread.pinned;
      saveThreadState();
      render();
      showToast(thread.pinned ? '会话已置顶' : '已取消置顶', 'info');
      break;
    }
    case 'rename-thread': {
      const thread = (state.threadsByUser[state.user.id] || []).find((item) => item.id === el.dataset.id);
      if (!thread) break;
      state.threadMenuOpen = false;
      state.modal = { type: 'rename-thread', id: thread.id };
      render();
      setTimeout(() => document.getElementById('thread-title')?.select(), 0);
      break;
    }
    case 'delete-thread': {
      const thread = (state.threadsByUser[state.user.id] || []).find((item) => item.id === el.dataset.id);
      if (!thread) break;
      state.threadMenuOpen = false;
      state.modal = { type: 'confirm-delete-thread', id: thread.id };
      render();
      break;
    }
    case 'confirm-delete-thread':
      deleteThread(el.dataset.id);
      break;
    case 'switch-thread': {
      if (state.qa.processing || state.qa.streaming) {
        showToast('请等待当前回答完成，或先停止生成', 'info');
        state.threadMenuOpen = false;
        render();
        break;
      }
      if (el.dataset.id === state.currentThreadId) {
        state.threadMenuOpen = false;
        render();
        break;
      }
      stopActiveStream(true);
      saveCurrentThread();
      ensureThreadsForUser(state.user);
      const thread = (state.threadsByUser[state.user.id] || []).find((item) => item.id === el.dataset.id);
      if (!thread) break;
      state.currentThreadId = thread.id;
      state.currentThreadIds[state.user.id] = thread.id;
      state.qa = {
        messages: thread.messages,
        processing: false,
        streaming: false,
        pendingClarification: thread.pendingClarification || null,
        lastExchange: thread.lastExchange || null,
      };
      state.qaDraft = '';
      state.threadMenuOpen = false;
      state.scrollChat = true;
      saveThreadState();
      render();
      break;
    }
    case 'switch-user':
      switchUser(el.dataset.user);
      break;
    case 'logout':
      logout();
      break;
    case 'open-settings':
      state.drawer = { type: 'settings' };
      state.userMenuOpen = false;
      state.notificationsOpen = false;
      state.threadMenuOpen = false;
      state.sidebarOpen = false;
      state.modal = null;
      render();
      break;
    case 'set-theme':
      if (!['light', 'dark', 'system'].includes(el.dataset.value)) break;
      state.prefs.theme = el.dataset.value;
      savePrefs();
      applyPreferences();
      render();
      setTimeout(() => document.querySelector(`[data-action="set-theme"][data-value="${state.prefs.theme}"]`)?.focus(), 0);
      showToast(state.prefs.theme === 'system'
        ? `已跟随系统（当前${resolvedTheme() === 'dark' ? '深色' : '浅色'}）`
        : `已切换为${state.prefs.theme === 'dark' ? '深色' : '浅色'}模式`, 'info');
      break;
    case 'set-bg':
      if (!BG_OPTIONS.some((item) => item.id === el.dataset.value)) break;
      state.prefs.background = el.dataset.value;
      savePrefs();
      render();
      setTimeout(() => document.querySelector(`[data-action="set-bg"][data-value="${state.prefs.background}"]`)?.focus(), 0);
      break;
    case 'set-accent':
      if (!ACCENT_OPTIONS.some((item) => item.id === el.dataset.value)) break;
      state.prefs.accent = el.dataset.value;
      savePrefs();
      render();
      setTimeout(() => document.querySelector(`[data-action="set-accent"][data-value="${state.prefs.accent}"]`)?.focus(), 0);
      break;
    case 'toggle-motion':
      state.prefs.reduceMotion = !state.prefs.reduceMotion;
      savePrefs();
      render();
      setTimeout(() => document.querySelector('[data-action="toggle-motion"]')?.focus(), 0);
      showToast(state.prefs.reduceMotion ? '已开启减少动效' : '已恢复界面动效', 'info');
      break;
    case 'set-default-view':
      if (!['home', 'qa'].includes(el.dataset.value)) break;
      state.prefs.defaultView = el.dataset.value;
      savePrefs();
      render();
      setTimeout(() => document.querySelector(`[data-action="set-default-view"][data-value="${state.prefs.defaultView}"]`)?.focus(), 0);
      showToast(state.prefs.defaultView === 'qa' ? '下次登录将直接进入问答助手' : '下次登录将进入首页工作台', 'info');
      break;
    case 'reset-preferences':
      state.prefs = { ...DEFAULT_PREFS };
      savePrefs();
      render();
      setTimeout(() => document.querySelector('[data-action="reset-preferences"]')?.focus(), 0);
      showToast('已恢复默认设置', 'info');
      break;
    case 'export-history':
      exportHistory();
      break;
    case 'settings-reset-demo':
      state.modal = { type: 'confirm-reset-demo' };
      render();
      break;
    case 'confirm-reset-demo':
      resetDemo();
      break;
    case 'open-guide':
      state.modal = { type: 'guide' };
      state.userMenuOpen = false;
      render();
      break;
    case 'reset-demo':
      resetDemo();
      break;
    case 'clear-followup':
      state.qa.lastExchange = null;
      render();
      showToast('已关闭追问上下文', 'info');
      break;
    case 'skip-clarification':
      skipClarification();
      break;
    case 'go-home':
      saveCurrentThread();
      state.view = 'home';
      state.sidebarOpen = false;
      state.userMenuOpen = false;
      state.notificationsOpen = false;
      state.threadMenuOpen = false;
      state.drawer = null;
      state.modal = null;
      state.scrollTop = true;
      render();
      showToast('已返回首页工作台', 'info');
      break;
    case 'ask-suggested':
      if (state.qa.processing || state.qa.streaming) {
        showToast('当前回答仍在生成，请稍候再试', 'info');
        break;
      }
      state.qa.pendingClarification = null;
      state.view = 'qa';
      state.scrollTop = true;
      askQuestion(el.dataset.question);
      break;
    case 'home-docs':
      state.view = 'docs';
      state.docsFilter = { kb: 'all', status: el.dataset.status || 'all', q: '' };
      state.scrollTop = true;
      render();
      if ((el.dataset.status || 'all') === 'all') {
        setTimeout(() => document.getElementById('doc-dropzone')?.scrollIntoView({ behavior: 'smooth', block: 'center' }), 0);
      }
      break;
    case 'quick-reply':
      askQuestion(el.dataset.text);
      break;
    case 'focus-composer': {
      const input = document.getElementById('qa-input');
      if (input) input.focus();
      break;
    }
    case 'open-citation':
      openCitation(el.dataset.doc, el.dataset.section, el.dataset.version);
      break;
    case 'scroll-citations': {
      const el = document.getElementById(`citations-${el.dataset.msg}`);
      if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
      break;
    }
    case 'copy-answer': {
      const msg = state.qa.messages.find((m) => m.id === el.dataset.msg);
      copyText(displayedAnswer(msg), '已复制回答');
      break;
    }
    case 'copy-citation': {
      const citation = findCitation(el.dataset.doc, el.dataset.section, el.dataset.version);
      if (!citation) break;
      copyText(
        `《${citation.docTitle}》· ${citation.section} · ${citation.version} · ${citation.kbName}`,
        '已复制引用',
      );
      break;
    }
    case 'stop-stream':
      stopActiveStream();
      break;
    case 'regenerate-answer':
      regenerateAnswer(el.dataset.msg);
      break;
    case 'feedback-up': {
      const msg = state.qa.messages.find((m) => m.id === el.dataset.msg);
      if (!msg) break;
      if (msg.feedback === 'up') {
        cancelFeedback(msg.id);
      } else {
        submitFeedback(msg.id, 'up', '');
      }
      break;
    }
    case 'feedback-down': {
      const msg = state.qa.messages.find((m) => m.id === el.dataset.msg);
      if (!msg) break;
      if (msg.feedback === 'down') {
        cancelFeedback(msg.id);
      } else {
        state.modal = { type: 'feedback-reason', messageId: el.dataset.msg };
        render();
      }
      break;
    }
    case 'transfer-ticket': {
      const sourceMsg = state.qa.messages.find((m) => m.id === el.dataset.msg);
      state.modal = {
        type: 'create-ticket',
        question: questionForMessage(el.dataset.msg),
        citations: sourceMsg?.payload?.citations || [],
      };
      render();
      break;
    }
    case 'open-create-ticket':
      state.modal = { type: 'create-ticket', question: getComposerText(), citations: [] };
      render();
      break;
    case 'open-ticket':
      state.modal = null;
      openTicket(el.dataset.id);
      break;
    case 'open-ticket-upload':
      document.getElementById(`ticket-attach-${el.dataset.id}`)?.click();
      break;
    case 'ticket-mode':
      state.ticketMode = el.dataset.mode;
      state.modal = null;
      render();
      setTimeout(() => document.getElementById('ticket-reply-input')?.focus(), 0);
      break;
    case 'open-canned-replies':
      state.modal = { type: 'canned-replies', ticketId: el.dataset.id };
      render();
      break;
    case 'use-canned-reply': {
      const reply = CANNED_REPLIES[Number(el.dataset.index)];
      if (!reply) break;
      state.ticketDraft = reply.text;
      state.ticketMode = 'reply';
      state.modal = null;
      render();
      setTimeout(() => document.getElementById('ticket-reply-input')?.focus(), 0);
      break;
    }
    case 'open-close-ticket':
      state.modal = { type: 'confirm-close-ticket', ticketId: el.dataset.id };
      render();
      break;
    case 'confirm-close-ticket':
      closeTicket(el.dataset.id);
      break;
    case 'open-cancel-ticket':
      state.modal = { type: 'confirm-cancel-ticket', ticketId: el.dataset.id };
      render();
      break;
    case 'confirm-cancel-ticket':
      cancelTicket(el.dataset.id);
      break;
    case 'open-doc':
      openDoc(el.dataset.id);
      break;
    case 'open-upload':
      if (event?.target?.closest?.('select, label, .upload-kb-field, input[type="file"]')) break;
      document.getElementById('doc-file')?.click();
      break;
    case 'simulate-upload':
      simulateUpload();
      break;
    case 'doc-stat':
      state.docsFilter.status = el.dataset.status || 'all';
      state.scrollTop = true;
      render();
      break;
    case 'dismiss-upload':
      state.uploadQueue = state.uploadQueue.filter((item) => item.id !== el.dataset.id);
      render();
      break;
    case 'upload-retry': {
      const item = state.uploadQueue.find((entry) => entry.id === el.dataset.id);
      if (!item) break;
      if (!state.docs.some((doc) => doc.id === item.docId)) {
        showToast('原文档已被删除，无法重试', 'info');
        break;
      }
      reindexDoc(item.docId, true);
      break;
    }
    case 'clear-upload-queue':
      state.uploadQueue = state.uploadQueue.filter((item) => item.status === 'queued' || item.status === 'parsing');
      render();
      showToast('已清除结束的上传记录', 'info');
      break;
    case 'ask-doc': {
      const doc = state.docs.find((d) => d.id === el.dataset.id);
      if (!doc) break;
      state.drawer = null;
      state.view = 'qa';
      state.qaDraft = `请总结《${doc.title}》的核心内容，并列出关键步骤。`;
      state.scrollTop = true;
      render();
      setTimeout(() => document.getElementById('qa-input')?.focus(), 0);
      showToast('问题已填入输入框，可直接发送', 'info');
      break;
    }
    case 'doc-action':
      handleDocAction(el.dataset.op, el.dataset.id);
      break;
    case 'confirm-delete-doc':
      deleteDoc(el.dataset.id);
      break;
    case 'filter-doc-kb':
      state.docsFilter.kb = el.dataset.kb;
      render();
      break;
    case 'filter-ticket-status':
      state.ticketFilter.status = el.dataset.status;
      render();
      break;
    case 'history-scope':
      state.historyFilter.scope = el.dataset.scope === 'all' ? 'all' : 'mine';
      state.historyFilter.userId = 'all';
      render();
      break;
    case 'filter-feedback-type':
      state.feedbackFilter.type = el.dataset.type;
      render();
      break;
    case 'reset-feedback-filter':
      state.feedbackFilter = { type: 'all', q: '', from: '', to: '', answerType: 'all', reason: 'all' };
      render();
      break;
    case 'reset-history-filter':
      state.historyFilter = { q: '', from: '', to: '', scope: isGlobalAdmin() ? 'all' : 'mine', userId: 'all' };
      render();
      break;
    case 'history-preset': {
      const key = el.dataset.days;
      const today = dateOffset(0);
      if (key === 'all') {
        state.historyFilter = { ...state.historyFilter, from: '', to: '' };
      } else if (key === 'today') {
        state.historyFilter = { ...state.historyFilter, from: today, to: today };
      } else {
        const days = key === '7' ? 7 : 30;
        state.historyFilter = { ...state.historyFilter, from: dateOffset(days - 1), to: today };
      }
      render();
      break;
    }
    case 'open-kb-members':
      state.modal = { type: 'kb-members', kbId: el.dataset.kb };
      render();
      break;
    case 'view-kb-docs':
      state.view = 'docs';
      state.docsFilter.kb = el.dataset.kb;
      state.scrollTop = true;
      render();
      break;
    case 'transfer-doc':
      state.modal = { type: 'transfer-doc', docId: el.dataset.id };
      render();
      break;
    case 'open-account-create':
      state.modal = { type: 'account-create' };
      render();
      break;
    case 'open-account-edit':
      state.modal = { type: 'account-edit', userId: el.dataset.user };
      render();
      break;
    case 'kb-tab':
      state.kbTab = el.dataset.tab === 'recycle' ? 'recycle' : 'active';
      render();
      break;
    case 'open-delete-kb':
      state.modal = { type: 'delete-kb', kbId: el.dataset.kb };
      render();
      break;
    case 'restore-kb':
      restoreKb(el.dataset.id);
      break;
    case 'open-create-kb':
      state.modal = { type: 'create-kb' };
      render();
      break;
    case 'open-feedback':
      state.modal = { type: 'feedback-detail', id: el.dataset.id };
      render();
      break;
    case 'open-history':
      state.modal = { type: 'history-detail', id: el.dataset.id };
      render();
      break;
    case 'copy-history-answer': {
      const h = state.history.find((item) => item.id === el.dataset.id);
      copyText(h?.answer || '', '已复制回答');
      break;
    }
    case 'reask-history': {
      const h = state.history.find((item) => item.id === el.dataset.id);
      if (!h) break;
      state.qaDraft = h.clarification ? `${h.question}（${h.clarification}）` : h.question;
      state.view = 'qa';
      state.modal = null;
      state.scrollTop = true;
      render();
      setTimeout(() => {
        const input = document.getElementById('qa-input');
        if (input) {
          input.focus();
          input.style.height = 'auto';
          input.style.height = `${Math.min(input.scrollHeight, 140)}px`;
        }
      }, 0);
      showToast('已填入问题，可直接发送或修改', 'info');
      break;
    }
    case 'delete-history':
      state.modal = { type: 'confirm-delete-history', id: el.dataset.id };
      render();
      break;
    case 'confirm-delete-history':
      state.history = state.history.filter((h) => h.id !== el.dataset.id);
      saveHistory();
      state.modal = null;
      render();
      showToast('历史记录已删除', 'info');
      break;
    case 'clear-history':
      state.modal = { type: 'confirm-clear-history' };
      render();
      break;
    case 'confirm-clear-history':
      state.history = state.history.filter((h) => h.userId !== state.user.id);
      saveHistory();
      state.historyFilter = { q: '', from: '', to: '', scope: 'mine', userId: 'all' };
      state.modal = null;
      render();
      showToast('我的历史记录已清空', 'info');
      break;
    case 'close-modal':
      if (el.classList.contains('modal-backdrop') && event.target !== el) return;
      state.modal = null;
      state.restoreContentFocus = true;
      render();
      break;
    case 'close-drawer':
      state.drawer = null;
      state.modal = null;
      state.restoreContentFocus = true;
      render();
      break;
    default:
      break;
  }
}

document.addEventListener('click', (event) => {
  const actionEl = event.target.closest('[data-action]');
  if (actionEl) {
    handleAction(actionEl.dataset.action, actionEl, event);
    return;
  }
  let changed = false;
  if (state.userMenuOpen && !event.target.closest('.user-menu-wrap')) {
    state.userMenuOpen = false;
    changed = true;
  }
  if (state.notificationsOpen && !event.target.closest('.notification-wrap')) {
    state.notificationsOpen = false;
    changed = true;
  }
  if (state.threadMenuOpen && !event.target.closest('.thread-menu-wrap')) {
    state.threadMenuOpen = false;
    changed = true;
  }
  if (changed) render();
});

document.addEventListener('submit', (event) => {
  const form = event.target.closest('[data-form]');
  if (!form) return;
  event.preventDefault();

  const type = form.dataset.form;
  const data = new FormData(form);

  if (type === 'login') {
    const email = String(data.get('email') || '').trim();
    const found = state.users.find((u) => u.email === email);
    loginAs(found ? found.id : state.selectedLoginUser);
    return;
  }

  if (type === 'search') {
    const q = String(data.get('query') || '').trim();
    const mode = state.modal?.mode || 'ask';
    if (mode === 'ask') {
      if (!q) return;
      state.modal = null;
      state.view = 'qa';
      state.scrollTop = true;
      render();
      askQuestion(q);
      return;
    }
    const results = searchDocs(q);
    if (!results.length) {
      showToast('没有找到匹配的文档片段', 'info');
      return;
    }
    const first = results[0];
    state.modal = null;
    state.drawer = { type: 'citation', citation: citationFrom(first.doc, first.sec.title) };
    render();
    return;
  }

  if (type === 'home-ask') {
    const q = String(data.get('question') || '').trim();
    if (!q) return;
    if (state.qa.processing || state.qa.streaming) {
      showToast('当前回答仍在生成，请稍候再试', 'info');
      return;
    }
    state.view = 'qa';
    state.scrollTop = true;
    askQuestion(q);
    return;
  }

  if (type === 'ask') {
    const ta = form.querySelector('textarea');
    const text = ta ? ta.value.trim() : '';
    if (!text || state.qa.processing || state.qa.streaming) return;
    ta.value = '';
    state.qaDraft = '';
    askQuestion(text);
    return;
  }

  if (type === 'rename-thread') {
    const id = form.dataset.id;
    const title = String(data.get('title') || '').trim();
    const thread = (state.threadsByUser[state.user?.id] || []).find((item) => item.id === id);
    if (!thread || !title) return;
    thread.title = title.slice(0, 40);
    saveThreadState();
    state.modal = null;
    state.restoreContentFocus = true;
    render();
    showToast('会话名称已更新');
    return;
  }

  if (type === 'create-ticket') {
    const question = String(data.get('question') || '').trim();
    const kbId = String(data.get('kb') || '');
    if (!question) return;
    const kb = kbId ? getKbById(kbId) : null;
    const citations = state.modal?.citations || [];
    const result = ensureTicket({
      question,
      reason: '用户手动创建',
      citations,
      source: 'manual',
      kbId: kbId || null,
      scopeKbs: kb ? [kb.name] : [],
    });

    state.modal = null;
    if (state.view === 'qa') {
      state.qa.messages.push({
        id: uid('m'),
        role: 'assistant',
        time: nowTime(),
        payload: { type: 'ticket', ticket: result.ticket, merged: false },
      });
      state.scrollChat = true;
      saveCurrentThread();
    }
    render();
    showToast(`工单 ${result.ticket.id} 已创建`);
    return;
  }

  if (type === 'ticket-reply') {
    const text = String(data.get('reply') || '').trim();
    if (!text) return;
    if (state.ticketMode === 'note') {
      sendTicketNote(form.dataset.ticket, text);
    } else {
      sendTicketReply(form.dataset.ticket, text, false);
    }
    return;
  }

  if (type === 'ticket-user-reply') {
    const text = String(data.get('reply') || '').trim();
    if (text) sendTicketReply(form.dataset.ticket, text, true);
    return;
  }

  if (type === 'feedback-reason') {
    const reason = String(data.get('reason') || '').trim();
    const note = String(data.get('note') || '').trim();
    submitFeedback(form.dataset.msg, 'down', note ? `${reason}：${note}` : reason);
    return;
  }

  if (type === 'replace-doc') {
    replaceDoc(form.dataset.id, String(data.get('version') || '').trim());
    return;
  }

  if (type === 'create-kb') {
    const name = String(data.get('name') || '').trim();
    if (!name) return;
    if (state.kbs.some((kb) => kb.name === name) || state.recycleBin.some((item) => item.kb.name === name)) {
      showToast('知识库名称已存在或仍在回收站保留期', 'warning');
      return;
    }
    const description = String(data.get('description') || '').trim();
    const color = String(data.get('color') || '#2563eb');
    state.kbs.push({
      id: uid('kb'),
      name,
      description,
      color,
      icon: 'book',
      members: [state.user.id],
      admins: [state.user.id],
    });
    state.modal = null;
    render();
    showToast('知识库已创建');
    return;
  }

  if (type === 'delete-kb') {
    const kbId = form.dataset.id;
    const kb = getKbById(kbId);
    const confirmName = String(data.get('confirmName') || '').trim();
    if (!kb) return;
    if (!canDeleteKb(kb)) {
      showToast('无权删除该知识库', 'error');
      return;
    }
    if (confirmName !== kb.name) {
      showToast('名称不匹配，未执行删除', 'warning');
      return;
    }
    deleteKb(kbId);
    return;
  }

  if (type === 'transfer-doc') {
    const doc = state.docs.find((d) => d.id === form.dataset.id);
    const owner = getUserById(String(data.get('owner') || ''));
    if (!doc || !owner) return;
    if (!adminKbs().some((kb) => kb.id === doc.kbId)) {
      showToast('无权转交该文档负责人', 'error');
      return;
    }
    doc.owner = owner.id;
    doc.updatedAt = nowStr();
    state.answerCache.clear();
    state.modal = null;
    render();
    showToast(`负责人已转交给 ${owner.name}`);
    return;
  }

  if (type === 'account-save') {
    const userId = form.dataset.user;
    const name = String(data.get('name') || '').trim();
    const email = String(data.get('email') || '').trim().toLowerCase();
    const roles = data.getAll('roles').map(String).filter((role) => ACCOUNT_ROLE_OPTIONS.some((item) => item.id === role));
    if (!name || !email || !roles.length) {
      showToast('请填写姓名、邮箱并至少选择一个角色', 'warning');
      return;
    }
    const existing = userId ? getUserById(userId) : null;
    if (!existing && state.users.some((u) => u.email.toLowerCase() === email)) {
      showToast('登录邮箱已存在', 'warning');
      return;
    }
    if (existing) {
      if (existing.id === state.user.id) {
        showToast('不能在这里修改当前登录账号的角色', 'warning');
        return;
      }
      existing.roles = roles;
      existing.roleLabel = roleLabelForRoles(roles);
      if (!existing.title) existing.title = existing.roleLabel;
      state.modal = null;
      render();
      showToast(`已更新 ${existing.name} 的全局角色`);
      return;
    }
    const palette = ['#2563eb', '#0f766e', '#b45309', '#7c3aed', '#be123c', '#0891b2'];
    const user = {
      id: `u${state.nextUserId++}`,
      name,
      initials: name.slice(0, 1),
      title: '演示账号',
      roles,
      roleLabel: roleLabelForRoles(roles),
      email,
      color: palette[state.users.length % palette.length],
    };
    state.users.push(user);
    state.modal = null;
    render();
    showToast(`账号 ${user.name} 已创建，可在登录页选择`);
    return;
  }

  if (type === 'kb-members') {
    const kb = getKbById(form.dataset.kb);
    if (!kb) return;
    const checked = [...form.querySelectorAll('input[name="members"]:checked')].map((i) => i.value);
    kb.members = Array.from(new Set([...checked, ...kb.admins, state.user.id]));
    state.modal = null;
    render();
    showToast('成员权限已更新');
  }
});

function rerenderPreserveFocus() {
  const active = document.activeElement;
  const id = active?.id;
  const start = active?.selectionStart;
  const end = active?.selectionEnd;
  render();
  if (id) {
    const el = document.getElementById(id);
    if (el) {
      el.focus();
      try {
        el.setSelectionRange(start, end);
      } catch (error) {
        // 非文本输入控件忽略
      }
    }
  }
}

function applyFilter(el) {
  const filter = el.dataset.filter;
  if (filter === 'doc-search') state.docsFilter.q = el.value;
  if (filter === 'doc-status') state.docsFilter.status = el.value;
  if (filter === 'ticket-search') state.ticketFilter.q = el.value;
  if (filter === 'ticket-sort') state.ticketFilter.sort = el.value;
  if (filter === 'ticket-kb') state.ticketFilter.kb = el.value;
  if (filter === 'ticket-source') state.ticketFilter.source = el.value;
  if (filter === 'ticket-creator') state.ticketFilter.creator = el.value;
  if (filter === 'account-search') state.accountFilter.q = el.value;
  if (filter === 'feedback-search') state.feedbackFilter.q = el.value;
  if (filter === 'feedback-from') state.feedbackFilter.from = el.value;
  if (filter === 'feedback-to') state.feedbackFilter.to = el.value;
  if (filter === 'feedback-answer-type') state.feedbackFilter.answerType = el.value;
  if (filter === 'feedback-reason') state.feedbackFilter.reason = el.value;
  if (filter === 'history-search') state.historyFilter.q = el.value;
  if (filter === 'history-from') state.historyFilter.from = el.value;
  if (filter === 'history-to') state.historyFilter.to = el.value;
  if (filter === 'history-user') state.historyFilter.userId = el.value;
  if (filter === 'search-query' && state.modal?.type === 'search') {
    state.modal.q = el.value;
    state.paletteIndex = -1;
  }
}

document.addEventListener('input', (event) => {
  const target = event.target;
  if (target.matches('textarea[data-autosize]')) {
    target.style.height = 'auto';
    target.style.height = `${Math.min(target.scrollHeight, 140)}px`;
  }
  if (target.id === 'ticket-reply-input') {
    state.ticketDraft = target.value;
  }
  if (target.matches('input[data-filter]')) {
    applyFilter(target);
    rerenderPreserveFocus();
  }
});

document.addEventListener('change', (event) => {
  const target = event.target;

  if (target.id === 'doc-file') {
    const files = target.files ? Array.from(target.files) : [];
    if (files.length) handleUploads(files);
    target.value = '';
    return;
  }

  if (target.id.startsWith('ticket-attach-')) {
    const file = target.files?.[0];
    const ticket = state.tickets.find((t) => t.id === target.dataset.ticket);
    if (file && ticket && isOpenTicket(ticket)) {
      ticket.messages.push({
        id: uid('m'),
        sender: state.user.id,
        text: '已添加附件',
        attachment: file.name,
        time: nowTime(),
      });
      ticket.updatedAt = nowStr();
      if (state.user.id === ticket.creator) {
        ticket.unreadFor = Array.from(new Set([...ticket.unreadFor, ...supportUserIds()]));
      } else {
        ticket.unreadFor = Array.from(new Set([...ticket.unreadFor, ticket.creator]));
      }
      render();
      showToast(`附件已添加：${file.name}（演示环境仅记录文件名）`, 'info');
    }
    target.value = '';
    return;
  }

  if (target.matches('select[data-filter]')) {
    applyFilter(target);
    rerenderPreserveFocus();
  }
});

document.addEventListener('dragover', (event) => {
  const zone = event.target.closest?.('#doc-dropzone');
  if (!zone) return;
  event.preventDefault();
  zone.classList.add('dragover');
  if (event.dataTransfer) event.dataTransfer.dropEffect = 'copy';
});

document.addEventListener('dragleave', (event) => {
  const zone = event.target.closest?.('#doc-dropzone');
  if (!zone) return;
  if (!zone.contains(event.relatedTarget)) zone.classList.remove('dragover');
});

document.addEventListener('drop', (event) => {
  const zone = event.target.closest?.('#doc-dropzone');
  if (!zone) return;
  event.preventDefault();
  zone.classList.remove('dragover');
  const files = event.dataTransfer?.files ? Array.from(event.dataTransfer.files) : [];
  if (files.length) handleUploads(files);
});

document.addEventListener('keydown', (event) => {
  if (event.key === 'Tab' && (state.modal || state.drawer)) {
    trapDialogFocus(event);
    return;
  }
  if (state.modal?.type === 'search' && (event.key === 'ArrowDown' || event.key === 'ArrowUp')) {
    event.preventDefault();
    movePaletteSelection(event.key === 'ArrowDown' ? 1 : -1);
    return;
  }
  if (state.modal?.type === 'search' && event.key === 'Enter' && state.paletteIndex >= 0
    && document.activeElement?.id === 'search-input') {
    event.preventDefault();
    activatePaletteSelection();
    return;
  }
  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
    if (!state.user) return;
    event.preventDefault();
    if (state.modal?.type === 'search') {
      state.modal = null;
    } else {
      state.userMenuOpen = false;
      state.notificationsOpen = false;
      state.modal = { type: 'search', mode: 'ask', q: '' };
      state.paletteIndex = -1;
    }
    render();
    setTimeout(() => document.getElementById('search-input')?.focus(), 0);
    return;
  }

  if (event.key === 'Escape') {
    if (state.modal) {
      state.modal = null;
      state.restoreContentFocus = true;
      render();
    } else if (state.drawer) {
      state.drawer = null;
      state.restoreContentFocus = true;
      render();
    } else if (state.userMenuOpen) {
      state.userMenuOpen = false;
      render();
    } else if (state.sidebarOpen) {
      state.sidebarOpen = false;
      render();
    }
    return;
  }

  if (event.target.id === 'qa-input' && event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    const form = event.target.closest('form');
    if (form) form.requestSubmit();
  }
});

/* ------------------------------
   20. 启动
   ------------------------------ */

if (typeof window !== 'undefined' && typeof window.matchMedia === 'function') {
  const systemTheme = window.matchMedia('(prefers-color-scheme: dark)');
  const onSystemThemeChange = () => {
    if (state.prefs.theme !== 'system') return;
    applyPreferences();
    render();
  };
  if (typeof systemTheme.addEventListener === 'function') {
    systemTheme.addEventListener('change', onSystemThemeChange);
  }
}

(function init() {
  const params = new URLSearchParams(window.location.search);
  const asUser = params.get('as');
  const user = asUser ? getUserById(asUser) : null;

  if (params.get('stage') === 'form') {
    state.loginStage = 'form';
  }

  if (user) {
    state.user = user;
    state.view = params.get('view') || (state.prefs.defaultView === 'qa' ? 'qa' : 'home');
    loadThreadForUser(user);
    state.scrollChat = state.qa.messages.length > 0;
    state.scrollTop = true;
  }

  render();
})();
