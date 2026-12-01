<!-- 应用外壳：可折叠侧栏 + 顶栏 + 内容区 -->
<template>
  <n-layout has-sider class="shell">
    <!-- 侧栏 -->
    <n-layout-sider
      bordered
      collapse-mode="width"
      :collapsed-width="64"
      :width="220"
      :collapsed="collapsed"
      show-trigger="bar"
      class="sider"
      @collapse="collapsed = true"
      @expand="collapsed = false"
    >
      <div class="brand" :class="{ mini: collapsed }">
        <div class="brand-mark">
          <n-icon :size="18"><PawOutline /></n-icon>
        </div>
        <transition name="fade">
          <span v-if="!collapsed" class="brand-name">羊病智能诊断</span>
        </transition>
      </div>

      <n-menu
        :value="activeKey"
        :collapsed="collapsed"
        :collapsed-width="64"
        :collapsed-icon-size="20"
        :options="menuOptions"
        @update:value="onMenu"
      />
    </n-layout-sider>

    <n-layout>
      <!-- 顶栏 -->
      <header class="topbar">
        <div class="topbar-left">
          <h1 class="page-title">{{ pageTitle }}</h1>
        </div>
        <div class="topbar-right">
          <n-tooltip trigger="hover">
            <template #trigger>
              <n-button quaternary circle size="small" @click="toggleTheme">
                <template #icon>
                  <n-icon><SunnyOutline v-if="isDark" /><MoonOutline v-else /></n-icon>
                </template>
              </n-button>
            </template>
            {{ isDark ? '切到浅色' : '切到深色' }}
          </n-tooltip>

          <n-dropdown :options="userOptions" trigger="click" @select="onUserAction">
            <button class="user-btn" type="button">
              <n-avatar round :size="28" class="avatar">
                {{ (displayName || 'U').slice(0, 1).toUpperCase() }}
              </n-avatar>
              <span class="user-name">{{ displayName || '未命名' }}</span>
              <n-tag v-if="isExpertRole" size="small" type="success" round>专家</n-tag>
            </button>
          </n-dropdown>
        </div>
      </header>

      <!-- 内容 -->
      <n-layout-content class="content" :native-scrollbar="false">
        <div class="content-inner">
          <router-view />
        </div>
      </n-layout-content>
    </n-layout>
  </n-layout>
</template>

<script setup lang="ts">
import { computed, h, onMounted, onUnmounted, ref, watch, type Component } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { NIcon, useDialog, useMessage, type MenuOption } from 'naive-ui'
import {
  PawOutline,
  PulseOutline,
  MedkitOutline,
  DocumentTextOutline,
  ReceiptOutline,
  LibraryOutline,
  SunnyOutline,
  MoonOutline,
  LogOutOutline,
  PersonOutline,
} from '@vicons/ionicons5'
import { clearAuth, getDisplayName, getRole } from '@/lib/api/client'
import { useTheme } from '@/design/useTheme'

const route = useRoute()
const router = useRouter()
const dialog = useDialog()
const message = useMessage()
const { isDark, toggle: toggleTheme } = useTheme()

const COLLAPSE_KEY = 'sheep_sider_collapsed'
const collapsed = ref(localStorage.getItem(COLLAPSE_KEY) === '1')

const displayName = ref(getDisplayName())
const isExpertRole = computed(() => ['expert', 'admin'].includes(getRole()))

/** 窄屏自动折叠；离开窄屏时恢复用户先前的手动选择 */
let mq: MediaQueryList | null = null
let userPref = localStorage.getItem(COLLAPSE_KEY) === '1'

function syncNarrow(e?: MediaQueryListEvent) {
  const narrow = e ? e.matches : !!mq?.matches
  collapsed.value = narrow ? true : userPref
}

onMounted(() => {
  mq = window.matchMedia('(max-width: 1024px)')
  syncNarrow()
  mq.addEventListener('change', syncNarrow)
})

onUnmounted(() => mq?.removeEventListener('change', syncNarrow))

function renderIcon(icon: Component) {
  return () => h(NIcon, null, { default: () => h(icon) })
}

const menuOptions = computed<MenuOption[]>(() => {
  const items: MenuOption[] = [
    {
      label: '智能诊断',
      key: '/diagnosis',
      icon: renderIcon(PulseOutline),
    },
    {
      label: '问诊记录',
      key: '/records',
      icon: renderIcon(ReceiptOutline),
    },
    {
      label: '病理检验录入',
      key: '/pathology',
      icon: renderIcon(DocumentTextOutline),
    },
  ]

  const expertItems: MenuOption[] = [
    {
      label: '专家工作台',
      key: '/expert',
      icon: renderIcon(MedkitOutline),
    },
    {
      label: '知识库管理',
      key: '/knowledge',
      icon: renderIcon(LibraryOutline),
    },
    {
      label: '处方管理',
      key: '/prescriptions',
      icon: renderIcon(ReceiptOutline),
    },
  ]

  if (isExpertRole.value) {
    items.push({ type: 'divider', key: 'd1' }, ...expertItems)
  }
  return items
})

// 直接按路径取 activeKey，避免子路由（详情页）时菜单高亮丢失
const activeKey = computed(() => {
  const p = route.path
  const hit = ['/diagnosis', '/records', '/pathology', '/expert', '/knowledge', '/prescriptions'].find(
    (k) => p === k || p.startsWith(k + '/'),
  )
  return hit || p
})

const pageTitle = computed(() => (route.meta.title as string) || '羊病智能诊断')

function onMenu(key: string) {
  if (key !== route.path) router.push(key)
}

const userOptions = [
  { label: '个人设置', key: 'profile', icon: renderIcon(PersonOutline) },
  { label: '退出登录', key: 'logout', icon: renderIcon(LogOutOutline) },
]

function onUserAction(key: string) {
  if (key === 'logout') {
    dialog.warning({
      title: '退出登录',
      content: '确认要退出当前账号吗？',
      positiveText: '退出',
      negativeText: '取消',
      onPositiveClick: () => {
        clearAuth()
        message.info('已退出登录')
        router.push('/login')
      },
    })
  } else {
    message.info('个人设置暂未开放')
  }
}

// 折叠状态持久化：只记用户的手动选择，窄屏临时折叠不覆盖
watch(collapsed, (v) => {
  if (!mq?.matches) userPref = v
  localStorage.setItem(COLLAPSE_KEY, userPref ? '1' : '0')
})
</script>

<style scoped>
.shell {
  height: 100vh;
}

.sider {
  background: var(--bg-subtle) !important;
  border-right: 1px solid var(--border-subtle);
}

/* 菜单：克制的选中态——左侧主色细条 + 表面底 + 深字 */
.sider :deep(.n-menu-item-content) {
  padding-left: 10px !important;
  margin: 1px 8px;
  border-radius: var(--radius-sm);
  transition: background var(--dur-fast) var(--ease);
}

.sider :deep(.n-menu-item-content::before) {
  left: 0 !important;
  right: 0 !important;
  border-radius: var(--radius-sm) !important;
  background: transparent !important;
}

.sider :deep(.n-menu-item-content:hover::before) {
  background: var(--bg-hover) !important;
}

.sider :deep(.n-menu-item-content-header) {
  font-size: var(--text-sm) !important;
  font-weight: 450;
  color: var(--text-secondary) !important;
}

/* 选中项：表面底 + 左侧主色细条（用 inset 阴影，不受 overflow 裁剪） */
.sider :deep(.n-menu-item-content--selected::before) {
  background: var(--bg-surface) !important;
  box-shadow: inset 2px 0 0 var(--brand-600), var(--shadow-xs) !important;
}

.sider :deep(.n-menu-item-content--selected .n-menu-item-content-header) {
  color: var(--text-primary) !important;
  font-weight: 600 !important;
}

.sider :deep(.n-menu-item-content--selected .n-icon) {
  color: var(--brand-600) !important;
}

.sider :deep(.n-menu-item-group-title) {
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--text-tertiary);
  padding: 14px 18px 6px;
}

.brand {
  height: 56px;
  display: flex;
  align-items: center;
  gap: var(--space-3);
  padding: 0 var(--space-4);
  border-bottom: 1px solid var(--border);
  overflow: hidden;
  white-space: nowrap;
}

.brand.mini {
  justify-content: center;
  padding: 0;
}

.brand-mark {
  width: 30px;
  height: 30px;
  flex: 0 0 30px;
  border-radius: var(--radius-sm);
  display: grid;
  place-items: center;
  background: var(--brand-600);
  color: var(--text-on-brand);
}

.brand-name {
  font-weight: 650;
  font-size: var(--text-md);
  color: var(--text);
  letter-spacing: -0.01em;
}

.topbar {
  height: 56px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 var(--space-6);
  border-bottom: 1px solid var(--border-subtle);
  background: var(--bg-surface);
}

.page-title {
  margin: 0;
  font-size: 15px;
  font-weight: 650;
  letter-spacing: -0.01em;
  color: var(--text-primary);
}

.topbar-right {
  display: flex;
  align-items: center;
  gap: var(--space-3);
}

.user-btn {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  padding: 4px 10px 4px 4px;
  border: 1px solid transparent;
  border-radius: var(--radius-full);
  background: transparent;
  cursor: pointer;
  transition: background var(--dur) var(--ease), border-color var(--dur) var(--ease);
}

.user-btn:hover {
  background: var(--surface-hover);
  border-color: var(--border);
}

.avatar {
  background: var(--brand-600);
  color: var(--text-on-brand);
  font-weight: 600;
}

.user-name {
  font-size: var(--text-base);
  color: var(--text);
}

.content {
  background: var(--bg-canvas);
  height: calc(100vh - 56px);
}

.content-inner {
  max-width: var(--content-max);
  margin: 0 auto;
  padding: var(--space-6);
}

.fade-enter-active,
.fade-leave-active {
  transition: opacity var(--dur-fast) var(--ease);
}
.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}
</style>
