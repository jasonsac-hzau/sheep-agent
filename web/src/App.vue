<!-- src/App.vue -->
<template>
  <!-- Naive UI 的配置层：主题 / 暗色 / 中文语言包 -->
  <n-config-provider
    :theme="naiveTheme"
    :theme-overrides="overrides"
    :locale="zhCN"
    :date-locale="dateZhCN"
  >
    <n-message-provider>
      <n-dialog-provider>
        <router-view />
      </n-dialog-provider>
    </n-message-provider>
  </n-config-provider>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { darkTheme as naiveDark, zhCN, dateZhCN } from 'naive-ui'
import { makeThemeOverrides } from '@/design/theme'
import { useTheme } from '@/design/useTheme'

const { mode } = useTheme()

const naiveTheme = computed(() => (mode.value === 'dark' ? naiveDark : null))
const overrides = computed(() => makeThemeOverrides(mode.value))
</script>
