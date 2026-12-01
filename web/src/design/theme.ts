/**
 * Naive UI 主题覆盖：把设计 token 映射成 Naive 的全局变量。
 *
 * 组件级的特殊样式尽量写在组件里（用 CSS 变量），这里只放**跨组件必须一致**的部分：
 * 主色、圆角、字号、表面色、描边、文字色。
 */

import type { GlobalThemeOverrides } from 'naive-ui'
import { palette, radius, fontSize, type Mode } from './tokens'

const FONT_FAMILY = [
  'Inter',
  '-apple-system',
  'BlinkMacSystemFont',
  '"Segoe UI"',
  '"PingFang SC"',
  '"Microsoft YaHei"',
  'Arial',
  'sans-serif',
].join(', ')

export function makeThemeOverrides(mode: Mode): GlobalThemeOverrides {
  const p = palette[mode]

  return {
    common: {
      // 品牌色：取品牌阶 600（暗色下 600 已经是提亮过的 #2dd4bf）
      primaryColor: p.brand[600],
      primaryColorHover: p.brand[500],
      primaryColorPressed: p.brand[700],
      primaryColorSuppl: p.brand[500],

      successColor: p.success,
      warningColor: p.warning,
      errorColor: p.danger,
      infoColor: p.info,

      textColorBase: p.text,
      textColor1: p.text,
      textColor2: p.textMuted,
      textColor3: p.textFaint,

      bodyColor: p.surfaceSunken,
      cardColor: p.surface,
      modalColor: p.surface,
      popoverColor: p.surfaceRaised,
      tableColor: p.surface,
      inputColor: p.surface,
      actionColor: p.surfaceRaised,
      hoverColor: p.surfaceHover,

      borderColor: p.border,
      dividerColor: p.border,

      borderRadius: radius.md,
      borderRadiusSmall: radius.sm,

      fontFamily: FONT_FAMILY,
      fontSize: fontSize.base,
      fontSizeMini: fontSize.xs,
      fontSizeTiny: fontSize.xs,
      fontSizeSmall: fontSize.sm,
      fontSizeMedium: fontSize.base,
      fontSizeLarge: fontSize.md,
      fontSizeHuge: fontSize.lg,

      heightSmall: '30px',
      heightMedium: '36px',
      heightLarge: '42px',
    },
    Card: {
      borderRadius: radius.md,
      color: p.surface,
      borderColor: p.border,
    },
    Button: {
      borderRadiusMedium: radius.sm,
      fontWeight: '500',
    },
    Input: {
      borderRadius: radius.sm,
    },
    DataTable: {
      borderRadius: radius.md,
      thColor: p.surfaceRaised,
      tdColor: p.surface,
      thTextColor: p.textMuted,
      thFontWeight: '600',
      borderColor: p.border,
    },
    Tag: {
      borderRadius: radius.sm,
    },
    Drawer: {
      color: p.surface,
    },
    Dialog: {
      borderRadius: radius.lg,
    },
  }
}
