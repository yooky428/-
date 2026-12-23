import { ref } from 'vue'
import { defineStore } from 'pinia'

export type ToastKind = 'success' | 'error' | 'info'

export interface Toast {
  id: number
  kind: ToastKind
  message: string
}

let nextId = 1

export const useToastStore = defineStore('toasts', () => {
  const items = ref<Toast[]>([])

  function remove(id: number): void {
    items.value = items.value.filter((toast) => toast.id !== id)
  }

  function push(message: string, kind: ToastKind = 'info', duration = 3600): number {
    const id = nextId++
    items.value = [...items.value, { id, kind, message }]
    if (duration > 0) {
      window.setTimeout(() => remove(id), duration)
    }
    return id
  }

  function success(message: string): number {
    return push(message, 'success')
  }

  function error(message: string): number {
    return push(message, 'error', 5200)
  }

  return { items, push, success, error, remove }
})
