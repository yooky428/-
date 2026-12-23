import { beforeEach, describe, expect, it } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { nextTick } from 'vue'

import { useThemeStore } from '@/stores/theme'
import { resetSystemTheme, setSystemDark } from './setup'

const STORAGE_KEY = 'zhihang.preferences.v1'

describe('主题与偏好 store', () => {
  beforeEach(() => {
    window.localStorage.clear()
    resetSystemTheme()
    document.documentElement.removeAttribute('data-theme')
    document.documentElement.removeAttribute('data-bg')
    document.documentElement.removeAttribute('data-accent')
    document.documentElement.classList.remove('reduce-motion')
    setActivePinia(createPinia())
  })

  it('默认使用系统主题并应用 data 属性', () => {
    const theme = useThemeStore()
    theme.init()

    expect(theme.preferences.theme).toBe('system')
    expect(theme.effectiveTheme).toBe('light')
    expect(document.documentElement.dataset.theme).toBe('light')
    expect(document.documentElement.dataset.bg).toBe('cloud')
  })

  it('切换深色主题后写入 DOM 与 localStorage', async () => {
    const theme = useThemeStore()
    theme.init()

    theme.setTheme('dark')
    await nextTick()

    expect(theme.effectiveTheme).toBe('dark')
    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(document.documentElement.style.colorScheme).toBe('dark')
    expect(JSON.parse(window.localStorage.getItem(STORAGE_KEY) ?? '{}')).toMatchObject({
      theme: 'dark',
    })
  })

  it('system 模式跟随系统偏好变化', async () => {
    const theme = useThemeStore()
    theme.init()
    expect(theme.effectiveTheme).toBe('light')

    setSystemDark(true)
    await nextTick()
    expect(theme.effectiveTheme).toBe('dark')
    expect(document.documentElement.dataset.theme).toBe('dark')

    setSystemDark(false)
    await nextTick()
    expect(theme.effectiveTheme).toBe('light')
  })

  it('背景与主色写入对应 data 属性', async () => {
    const theme = useThemeStore()
    theme.init()

    theme.setBackground('sky')
    theme.setAccent('teal')
    await nextTick()

    expect(document.documentElement.dataset.bg).toBe('sky')
    expect(document.documentElement.dataset.accent).toBe('teal')
  })

  it('减少动效开关切换根节点 class', async () => {
    const theme = useThemeStore()
    theme.init()

    theme.setReduceMotion(true)
    await nextTick()
    expect(document.documentElement.classList.contains('reduce-motion')).toBe(true)

    theme.setReduceMotion(false)
    await nextTick()
    expect(document.documentElement.classList.contains('reduce-motion')).toBe(false)
  })

  it('reset 恢复默认偏好', async () => {
    const theme = useThemeStore()
    theme.init()
    theme.setTheme('dark')
    theme.setAccent('violet')
    await nextTick()

    theme.reset()
    await nextTick()

    expect(theme.preferences).toMatchObject({
      theme: 'system',
      background: 'cloud',
      accent: 'indigo',
      reduceMotion: false,
      defaultPage: 'home',
    })
    expect(document.documentElement.dataset.accent).toBe('indigo')
  })

  it('忽略损坏的本地存储数据', () => {
    window.localStorage.setItem(STORAGE_KEY, '{not-json')
    const theme = useThemeStore()
    expect(theme.preferences.theme).toBe('system')
  })

  it('清理 localStorage 中的非法枚举值', () => {
    window.localStorage.setItem(
      STORAGE_KEY,
      JSON.stringify({ theme: 'neon', background: 'pink', accent: 'gold', defaultPage: 'x' }),
    )
    const theme = useThemeStore()
    expect(theme.preferences).toMatchObject({
      theme: 'system',
      background: 'cloud',
      accent: 'indigo',
      defaultPage: 'home',
    })
  })
})
