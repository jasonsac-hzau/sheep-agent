<!-- 智能诊断主页面：左会话 + 右结论 -->
<template>
  <div class="diag">
    <!-- 工具条：会话信息 + 操作 -->
    <header class="toolbar">
      <div class="tb-left">
        <div class="session-badge" :class="{ live: active }">
          <span class="pulse" />
          <span class="sno tabular">{{ sessionNo || '未建档' }}</span>
        </div>
        <n-tag size="small" :bordered="false" class="mode-tag">{{ modeText }}</n-tag>
        <span v-if="sheepId" class="sheep-id">羊号 {{ sheepId }}</span>
      </div>

      <div class="tb-right">
        <n-button @click="formRef?.open()">
          <template #icon><n-icon><AddOutline /></n-icon></template>
          补充信息
        </n-button>
        <n-button :disabled="!active" quaternary @click="onRebuild">
          <template #icon><n-icon><RefreshOutline /></n-icon></template>
          重建
        </n-button>
        <n-tooltip :disabled="canSave">
          <template #trigger>
            <n-button type="primary" :disabled="!canSave" @click="onSave">
              <template #icon><n-icon><SaveOutline /></n-icon></template>
              保存病历
            </n-button>
          </template>
          至少给出方向后才能保存
        </n-tooltip>
      </div>
    </header>

    <!-- 红旗：命中烈性病时置顶，优先于一切结论 -->
    <div v-if="redflag" class="redflag">
      <div class="rf-head">
        <n-icon size="18"><WarningOutline /></n-icon>
        <strong>{{ redflag.disease }}</strong>
        <n-tag size="small" type="error" :bordered="false">立即处置</n-tag>
      </div>
      <p class="rf-reason">{{ redflag.reason }}</p>
      <ul class="rf-actions">
        <li v-for="a in redflag.actions" :key="a">{{ a }}</li>
      </ul>
      <p v-if="redflag.protect?.length" class="rf-protect">
        人员防护：{{ redflag.protect.join('；') }}
      </p>
    </div>

    <!-- 主体：两栏 -->
    <div class="body">
      <div class="left">
        <ChatStream
          ref="chatRef"
          :messages="messages"
          :active="active"
          :sending="sending"
          :model-notice="modelNotice"
          :thinking-count="thinking.length"
          :trace-count="traceSteps.length"
          :trace-ms="traceMs"
          :thinking-open="thinkingOpen"
          :user-initial="userInitial"
          @send="onSend"
          @pick="onPick"
          @start="formRef?.open()"
          @toggle-thinking="onToggleThinking"
        />
      </div>

      <div class="right">
        <ConclusionPanel :impression="impression" :sections="sections" @ask="onPick" />
      </div>
    </div>

    <SessionForm ref="formRef" :setup="setup" @save="onSetupSave" />
    <ThinkingDrawer
      :show="thinkingOpen"
      @update:show="onThinkingShow"
      :steps="traceSteps"
      :thinking="thinking"
      :reasoning="reasoning"
      :sending="sending"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useMessage, useDialog } from 'naive-ui'
import { AddOutline, RefreshOutline, SaveOutline, WarningOutline } from '@vicons/ionicons5'
import ChatStream from './components/ChatStream.vue'
import ConclusionPanel from './components/ConclusionPanel.vue'
import SessionForm from './components/SessionForm.vue'
import ThinkingDrawer from './components/ThinkingDrawer.vue'
import { useConsultation } from './useConsultation'
import { getDisplayName } from '@/lib/api/client'

const message = useMessage()
const dialog = useDialog()

const formRef = ref<InstanceType<typeof SessionForm> | null>(null)
const chatRef = ref<InstanceType<typeof ChatStream> | null>(null)
const thinkingOpen = ref(false)
// 默认展开：每轮提问自动打开；用户手动收起后不再自动弹出
const thinkingAuto = ref(true)

const {
  setup,
  redflag,
  sessionNo,
  sheepId,
  modeText,
  messages,
  thinking,
  reasoning,
  traceSteps,
  impression,
  sections,
  modelNotice,
  sending,
  active,
  canSave,
  restore,
  send,
  rebuild,
  saveRecord,
} = useConsultation()

const traceMs = computed(() =>
  Math.round(traceSteps.value.reduce((sum, s) => sum + (s.duration_ms || 0), 0)),
)

const userInitial = computed(() => (getDisplayName() || 'U').slice(0, 1).toUpperCase())

function onSetupSave(next: any) {
  Object.assign(setup, next)
}

function onSend(text: string) {
  if (thinkingAuto.value) thinkingOpen.value = true
  send(text)
}

function onToggleThinking() {
  thinkingOpen.value = !thinkingOpen.value
  if (!thinkingOpen.value) thinkingAuto.value = false
}

function onThinkingShow(show: boolean) {
  thinkingOpen.value = show
  if (!show) thinkingAuto.value = false
}

/** 点击「待补充」chip 或空态示例：填进输入框，让用户自己确认后再发 */
function onPick(text: string) {
  chatRef.value?.insert(text)
}

async function onRebuild() {
  dialog.warning({
    title: '重建问诊',
    content: '当前会话将被结束，已产生的对话不会保存。确定重建吗？',
    positiveText: '重建',
    negativeText: '取消',
    onPositiveClick: async () => {
      thinkingAuto.value = true
      await rebuild()
    },
  })
}

async function onSave() {
  try {
    const res: any = await saveRecord()
    message.success(res?.idempotent ? '该病历已保存过，未重复创建' : '病历已保存')
  } catch (e: any) {
    message.error(e?.message || '保存失败')
  }
}

onMounted(() => {
  // 刷新后恢复上次会话；失败则保持新会话
  restore()
})
</script>

<style scoped>
.diag {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
  height: calc(100vh - 56px - var(--space-6) * 2);
  min-height: 520px;
  /* 顶部一层极淡的品牌光晕，避免整页"一片死白" */
  background:
    radial-gradient(900px 320px at 18% -10%, var(--grad-brand-soft), transparent 70%),
    radial-gradient(620px 260px at 95% -5%, var(--brand-50), transparent 65%);
  background-repeat: no-repeat;
}

/* ---- 工具条 ---- */
.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-4);
  padding: var(--space-3) var(--space-4);
  border-radius: var(--radius-md);
  background: var(--bg-surface);
  border: 1px solid var(--border-subtle);
  box-shadow: var(--shadow-1);
}

.tb-left {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  min-width: 0;
}

.session-badge {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 4px 12px 4px 10px;
  border-radius: var(--radius-full);
  background: var(--surface-sunken);
  font-size: var(--text-sm);
  color: var(--text-muted);
}

.pulse {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--text-faint);
}

.session-badge.live {
  background: var(--brand-50);
  color: var(--brand-700);
}

.session-badge.live .pulse {
  background: var(--brand-500);
  box-shadow: 0 0 0 0 rgba(20, 184, 166, 0.5);
  animation: pulse 2s infinite;
}

@keyframes pulse {
  0% {
    box-shadow: 0 0 0 0 rgba(20, 184, 166, 0.45);
  }
  70% {
    box-shadow: 0 0 0 7px rgba(20, 184, 166, 0);
  }
  100% {
    box-shadow: 0 0 0 0 rgba(20, 184, 166, 0);
  }
}

.sno {
  font-weight: 600;
}

.mode-tag {
  background: var(--brand-50);
  color: var(--brand-700);
}

.sheep-id {
  font-size: var(--text-sm);
  color: var(--text-faint);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tb-right {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  flex: 0 0 auto;
}

/* ---- 红旗 ---- */
.redflag {
  padding: var(--space-3) var(--space-4);
  border-radius: var(--radius-md);
  background: var(--danger-50, #fef2f2);
  border: 1px solid var(--danger-300, #fca5a5);
  border-left: 4px solid var(--danger-500, #dc2626);
  color: var(--danger-800, #991b1b);
  max-height: 38vh;
  overflow-y: auto;
}

.rf-head {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  font-size: var(--text-base);
}

.rf-reason {
  margin: var(--space-2) 0;
  font-size: var(--text-sm);
  line-height: 1.6;
}

.rf-actions {
  margin: 0;
  padding-left: 1.1rem;
  font-size: var(--text-sm);
  line-height: 1.8;
}

.rf-protect {
  margin: var(--space-2) 0 0;
  font-size: var(--text-xs);
  color: var(--danger-700, #b91c1c);
}

/* ---- 两栏 ---- */
.body {
  flex: 1;
  min-height: 0;
  display: grid;
  grid-template-columns: minmax(0, 1fr) 380px;
  gap: var(--space-4);
}

.left,
.right {
  min-height: 0;
  border-radius: var(--radius-md);
  background: var(--bg-surface);
  border: 1px solid var(--border-subtle);
  box-shadow: var(--shadow-1);
  overflow: hidden;
  transition: box-shadow var(--dur-slow) var(--ease-out);
}

.left:hover,
.right:hover {
  box-shadow: var(--shadow-2);
}

/* 窄屏：结论面板移到下方 */
@media (max-width: 1100px) {
  .body {
    grid-template-columns: 1fr;
    grid-template-rows: minmax(300px, 1fr) auto;
  }
  .right {
    max-height: 38vh;
  }
}
</style>
