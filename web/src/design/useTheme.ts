/**
 * 主题管理：light / dark 两档，持久化到 localStorage，写在 <html data-theme>。
 *
 * 单一状态（模块级 ref）保证所有组件读到同一个值；不使用 Pinia 是为了
 * 让 App.vue 在 pinia 挂载前也能安全读取。
 */

import { computed, ref } from 'vue'
import type { Mode } from '@/design/tokens'

const STORAGE_KEY = 'sheep_theme'

function initialMode(): Mode {
  const saved = localStorage.getItem(STORAGE_KEY)
  if (saved === 'light' || saved === 'dark') return saved
  // 没有显式选择时跟随系统
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

const mode = ref<Mode>(initialMode())

function apply(next: Mode) {
  document.documentElement.dataset.theme = next
}

// 模块加载即应用一次，避免首帧闪白
apply(mode.value)

export function useTheme() {
  const isDark = computed(() => mode.value === 'dark')

  function setMode(next: Mode) {
    mode.value = next
    localStorage.setItem(STORAGE_KEY, next)
    apply(next)
  }

  function toggle() {
    setMode(mode.value === 'dark' ? 'light' : 'dark')
  }

  return { mode, isDark, setMode, toggle }
}
