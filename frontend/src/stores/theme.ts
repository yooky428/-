import { computed, ref, watch } from 'vue'
import { defineStore } from 'pinia'

export type ThemeMode = 'light' | 'dark' | 'system'
export type BackgroundTone = 'cloud' | 'mist' | 'sky' | 'warm'
export type AccentColor = 'indigo' | 'blue' | 'teal' | 'violet'
export type DefaultPage = 'home' | 'qa' | 'tickets' | 'history'

export interface Preferences {
  theme: ThemeMode
  background: BackgroundTone
  accent: AccentColor
  reduceMotion: boolean
  defaultPage: DefaultPage
}

const STORAGE_KEY = 'zhihang.preferences.v1'

const THEMES: readonly ThemeMode[] = ['light', 'dark', 'system']
const BACKGROUNDS: readonly BackgroundTone[] = ['cloud', 'mist', 'sky', 'warm']
const ACCENTS: readonly AccentColor[] = ['indigo', 'blue', 'teal', 'violet']
const PAGES: readonly DefaultPage[] = ['home', 'qa', 'tickets', 'history']

const DEFAULT_PREFERENCES: Preferences = {
  theme: 'system',
  background: 'cloud',
  accent: 'indigo',
  reduceMotion: false,
  defaultPage: 'home',
}

function includes<T extends string>(values: readonly T[], value: unknown): value is T {
  return typeof value === 'string' && (values as readonly string[]).includes(value)
}

function loadPreferences(): Preferences {
  if (typeof window === 'undefined') return { ...DEFAULT_PREFERENCES }
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY)
    if (!raw) return { ...DEFAULT_PREFERENCES }
    const parsed = JSON.parse(raw) as Partial<Preferences>
    return {
      theme: includes(THEMES, parsed.theme) ? parsed.theme : DEFAULT_PREFERENCES.theme,
      background: includes(BACKGROUNDS, parsed.background)
        ? parsed.background
        : DEFAULT_PREFERENCES.background,
      accent: includes(ACCENTS, parsed.accent) ? parsed.accent : DEFAULT_PREFERENCES.accent,
      reduceMotion:
        typeof parsed.reduceMotion === 'boolean'
          ? parsed.reduceMotion
          : DEFAULT_PREFERENCES.reduceMotion,
      defaultPage: includes(PAGES, parsed.defaultPage)
        ? parsed.defaultPage
        : DEFAULT_PREFERENCES.defaultPage,
    }
  } catch {
    return { ...DEFAULT_PREFERENCES }
  }
}

export const useThemeStore = defineStore('theme', () => {
  const preferences = ref<Preferences>(loadPreferences())
  const systemPrefersDark = ref(false)
  let mediaQuery: MediaQueryList | null = null

  const effectiveTheme = computed<'light' | 'dark'>(() =>
    preferences.value.theme === 'system'
      ? systemPrefersDark.value
        ? 'dark'
        : 'light'
      : preferences.value.theme,
  )

  function applyPreferences(): void {
    if (typeof document === 'undefined') return
    const root = document.documentElement
    root.dataset.theme = effectiveTheme.value
    root.dataset.bg = preferences.value.background
    root.dataset.accent = preferences.value.accent
    root.classList.toggle('reduce-motion', preferences.value.reduceMotion)
    root.style.colorScheme = effectiveTheme.value
  }

  function persist(): void {
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(preferences.value))
    } catch {
      // 隐私模式或存储已满时忽略，不影响当前会话。
    }
  }

  function handleSystemChange(event: MediaQueryListEvent): void {
    systemPrefersDark.value = event.matches
    applyPreferences()
  }

  function init(): void {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return
    mediaQuery = window.matchMedia('(prefers-color-scheme: dark)')
    systemPrefersDark.value = mediaQuery.matches
    mediaQuery.addEventListener('change', handleSystemChange)
    applyPreferences()
  }

  function dispose(): void {
    mediaQuery?.removeEventListener('change', handleSystemChange)
    mediaQuery = null
  }

  function setTheme(theme: ThemeMode): void {
    preferences.value.theme = theme
  }

  function setBackground(background: BackgroundTone): void {
    preferences.value.background = background
  }

  function setAccent(accent: AccentColor): void {
    preferences.value.accent = accent
  }

  function setReduceMotion(reduceMotion: boolean): void {
    preferences.value.reduceMotion = reduceMotion
  }

  function setDefaultPage(defaultPage: DefaultPage): void {
    preferences.value.defaultPage = defaultPage
  }

  function reset(): void {
    preferences.value = { ...DEFAULT_PREFERENCES }
  }

  watch(
    preferences,
    () => {
      persist()
      applyPreferences()
    },
    { deep: true },
  )

  return {
    preferences,
    effectiveTheme,
    init,
    dispose,
    setTheme,
    setBackground,
    setAccent,
    setReduceMotion,
    setDefaultPage,
    reset,
  }
})
