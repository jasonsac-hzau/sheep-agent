/**
 * 设计 token 的 JS 镜像。
 *
 * CSS 变量（tokens.css）用于样式，这份用于需要**真实色值**的地方：
 * Naive UI 的 themeOverrides、图表配色、动态 style 等。
 *
 * 两边必须同步修改——这是唯一的双写点，改动时请同时改 tokens.css。
 */

export type Mode = 'light' | 'dark'

const light = {
  brand: {
    50: '#f0fdfa',
    100: '#ccfbf1',
    200: '#99f6e4',
    300: '#5eead4',
    400: '#2dd4bf',
    500: '#14b8a6',
    600: '#0d9488',
    700: '#0f766e',
    800: '#115e59',
    900: '#134e4a',
  },
  surface: '#ffffff',
  surfaceRaised: '#f8fafc',
  surfaceSunken: '#f1f5f9',
  surfaceHover: '#f1f5f9',
  border: '#e2e8f0',
  borderStrong: '#cbd5e1',
  text: '#0f172a',
  textMuted: '#475569',
  textFaint: '#94a3b8',
  textOnBrand: '#ffffff',
  success: '#16a34a',
  warning: '#d97706',
  danger: '#dc2626',
  info: '#0284c7',
} as const

const dark: typeof light = {
  brand: {
    50: '#042f2e',
    100: '#134e4a',
    200: '#115e59',
    300: '#0f766e',
    400: '#0d9488',
    500: '#14b8a6',
    600: '#2dd4bf',
    700: '#5eead4',
    800: '#99f6e4',
    900: '#ccfbf1',
  },
  surface: '#0b1220',
  surfaceRaised: '#131c2b',
  surfaceSunken: '#070d17',
  surfaceHover: '#1a2537',
  border: '#1e293b',
  borderStrong: '#334155',
  text: '#e2e8f0',
  textMuted: '#94a3b8',
  textFaint: '#64748b',
  textOnBrand: '#04201f',
  success: '#22c55e',
  warning: '#f59e0b',
  danger: '#ef4444',
  info: '#38bdf8',
}

export const palette = { light, dark }

export const radius = { sm: '6px', md: '10px', lg: '14px', full: '999px' } as const

export const fontSize = {
  xs: '12px',
  sm: '13px',
  base: '14px',
  md: '16px',
  lg: '20px',
  xl: '28px',
} as const

export const spacing = {
  1: '4px',
  2: '8px',
  3: '12px',
  4: '16px',
  5: '20px',
  6: '24px',
  8: '32px',
  10: '40px',
  12: '48px',
} as const

/** 置信度 / 阶段 / 状态共用的语义色取值 */
export function graduateColor(mode: Mode, grade?: string): string {
  const p = palette[mode]
  if (grade === 'high') return p.success
  if (grade === 'medium') return p.warning
  if (grade === 'low') return p.textFaint
  return p.brand[600]
}
