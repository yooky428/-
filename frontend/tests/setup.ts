import { vi } from 'vitest'

type MediaListener = (event: MediaQueryListEvent) => void

let systemDark = false
const listeners = new Set<MediaListener>()

function createMediaQueryList(query: string): MediaQueryList {
  const mql = {
    media: query,
    onchange: null,
    get matches() {
      return query.includes('prefers-color-scheme: dark') ? systemDark : false
    },
    addEventListener: (type: string, listener: MediaListener) => {
      if (type === 'change') listeners.add(listener)
    },
    removeEventListener: (type: string, listener: MediaListener) => {
      if (type === 'change') listeners.delete(listener)
    },
    addListener: (listener: MediaListener) => listeners.add(listener),
    removeListener: (listener: MediaListener) => listeners.delete(listener),
    dispatchEvent: () => true,
  }
  return mql as unknown as MediaQueryList
}

Object.defineProperty(window, 'matchMedia', {
  writable: true,
  configurable: true,
  value: vi.fn((query: string) => createMediaQueryList(query)),
})

/** 在测试中切换系统深色偏好并通知所有监听器。 */
export function setSystemDark(value: boolean): void {
  systemDark = value
  const event = { matches: value, media: '(prefers-color-scheme: dark)' } as MediaQueryListEvent
  listeners.forEach((listener) => listener(event))
}

/** 重置系统偏好，供 beforeEach 使用。 */
export function resetSystemTheme(): void {
  systemDark = false
  listeners.clear()
}
