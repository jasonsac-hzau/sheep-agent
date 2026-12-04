<!-- 会话流：消息列表 + 思考抽屉 + 输入区 -->
<template>
  <section class="chat">
    <div ref="listRef" class="list" @wheel.passive="onWheel">
      <TransitionGroup name="msg">
        <div v-for="(m, i) in messages" :key="i" :class="['row', m.role]">
          <n-avatar v-if="m.role === 'ai'" round :size="30" class="avatar ai">
            <n-icon :size="17"><PulseOutline /></n-icon>
          </n-avatar>
          <div class="bubble-wrap">
            <InlineThinking
              v-if="m.role === 'ai' && (m.steps?.length || m.reasoning || m.live)"
              :steps="visibleSteps(m)"
              :reasoning="m.reasoning || ''"
              :live="!!m.live"
              :collapsed="!!m.collapsed"
              @toggle="toggleThinking(i)"
              @collapse="collapseThinking(i)"
            />
            <div :class="['bubble', m.role]">
              <MarkdownView v-if="m.role === 'ai' && m.text" :text="m.text" />
              <template v-else-if="m.text">{{ m.text }}</template>
              <span v-else-if="m.streaming" class="typing"><i /><i /><i /></span>
            </div>
            <div class="meta">
              <span class="who">{{ m.role === 'ai' ? '诊断助手' : '我' }}</span>
              <span class="dot-sep">·</span>
              <span class="time tabular">{{ m.time }}</span>
            </div>
          </div>
          <n-avatar v-if="m.role === 'user'" round :size="30" class="avatar user">
            {{ userInitial }}
          </n-avatar>
        </div>
      </TransitionGroup>

      <!-- 空态：引导启动 -->
      <div v-if="!messages.length" class="empty-start">
        <div class="es-icon">
          <n-icon :size="26"><PulseOutline /></n-icon>
        </div>
        <h3 class="es-title">说说羊的情况</h3>
        <p class="es-desc">
          用大白话描述就行：哪里不对、多久了、几只发病。信息够就直接给结论；
          不够只会问你一个最关键的问题。
        </p>
        <n-button size="large" class="es-btn" secondary @click="$emit('start')">
          <template #icon><n-icon><AddOutline /></n-icon></template>
          补充体温 / 日龄等信息（选填）
        </n-button>

        <div class="es-steps">
          <div class="es-step"><span class="n">1</span>描述看到的表现</div>
          <div class="es-step"><span class="n">2</span>必要时回答一个问题</div>
          <div class="es-step"><span class="n">3</span>拿到候选病与依据</div>
        </div>

        <div class="es-examples">
          <p class="ex-hint">或直接试试这些描述：</p>
          <div class="ex-list">
            <button v-for="ex in EXAMPLES" :key="ex" type="button" class="ex-chip" @click="$emit('pick', ex)">
              {{ ex }}
            </button>
          </div>
        </div>
      </div>
    </div>

    <div v-if="modelNotice" class="notice-bar">
      <n-tag size="small" type="warning" round>{{ modelNotice }}</n-tag>
    </div>

    <!-- 输入 -->
    <footer class="composer">
      <n-input
        v-model:value="draft"
        type="textarea"
        :rows="2"
        :autosize="{ minRows: 2, maxRows: 5 }"
        :disabled="!active || sending"
        :placeholder="'例如：羊羔拉稀两天了，不吃奶，没精神'"
        @keydown="onKeydown"
      />
      <n-button
        type="primary"
        :loading="sending"
        :disabled="!active || !draft.trim()"
        class="send"
        @click="submit"
      >
        发送
      </n-button>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { PulseOutline, AddOutline } from '@vicons/ionicons5'
import MarkdownView from '@/components/ui/MarkdownView.vue'
import InlineThinking from './InlineThinking.vue'
import type { ChatMessage } from '../useConsultation'

const props = defineProps<{
  messages: ChatMessage[]
  active: boolean
  sending: boolean
  modelNotice: string
  scrollTick: number
  userInitial: string
}>()

const emit = defineEmits<{
  send: [string]
  pick: [string]
  start: []
}>()

const EXAMPLES = [
  '不吃草两天了，瘤胃摸起来很硬',
  '体温 41℃，精神沉郁，腹泻带血',
  '产后三天，站不起来，耳朵冰凉',
]

const draft = ref('')
const listRef = ref<HTMLElement | null>(null)

function visibleSteps(m: ChatMessage) {
  const all = m.steps || []
  return m.visibleSteps === undefined ? all : all.slice(0, m.visibleSteps)
}

function toggleThinking(index: number) {
  const m = props.messages[index]
  if (m) m.collapsed = !m.collapsed
}

/** 思考结束：无条件收起，只留一行摘要 */
function collapseThinking(index: number) {
  const m = props.messages[index]
  if (m) m.collapsed = true
}

function onKeydown(e: KeyboardEvent) {
  if (e.key !== 'Enter') return
  if (e.shiftKey) return // Shift+Enter 换行
  if (e.isComposing || e.keyCode === 229) return // 输入法候选
  e.preventDefault()
  submit()
}

function submit() {
  const t = draft.value.trim()
  if (!t || !props.active || props.sending) return
  hold = false
  emit('send', t)
  draft.value = ''
}

let scrollRaf = 0
let hold = false

function onWheel(e: WheelEvent) {
  const el = listRef.value
  if (!el) return
  if (e.deltaY < 0) {
    hold = true
    cancelAnimationFrame(scrollRaf)
    scrollRaf = 0
    return
  }
  if (el.scrollHeight - el.scrollTop - el.clientHeight < 120) hold = false
}

/** 持续缓动跟随底部；用户上翻时暂停 */
function followBottom() {
  if (hold) return
  if (typeof requestAnimationFrame === 'undefined') {
    const el = listRef.value
    if (el) el.scrollTop = el.scrollHeight
    return
  }
  if (scrollRaf) return

  const step = () => {
    const el = listRef.value
    if (!el) {
      scrollRaf = 0
      return
    }
    const target = el.scrollHeight - el.clientHeight
    const diff = target - el.scrollTop
    if (Math.abs(diff) < 1) {
      el.scrollTop = target
      scrollRaf = 0
      return
    }
    if (hold) {
      scrollRaf = 0
      return
    }
    el.scrollTop += diff * 0.16
    scrollRaf = requestAnimationFrame(step)
  }
  scrollRaf = requestAnimationFrame(step)
}

/** 新消息或流式增量到达时平滑跟随 */
watch(
  () =>
    `${props.scrollTick}|${props.messages
      .map(
        (m) =>
          m.text.length +
          (m.steps || []).reduce((n, s) => n + (s.reasoning?.length || 0), 0),
      )
      .join(',')}`,
  async () => {
    await nextTick()
    followBottom()
  },
)

onBeforeUnmount(() => cancelAnimationFrame(scrollRaf))

defineExpose({ insert: (t: string) => (draft.value = t) })
</script>

<style scoped>
.chat {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  position: relative;
}

/* 消息区顶部渐隐，滚动时内容不会硬切在边线上 */
.chat::before {
  content: '';
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  height: 18px;
  background: linear-gradient(to bottom, var(--surface), transparent);
  pointer-events: none;
  z-index: 1;
}

.list {
  flex: 1;
  overflow-y: auto;
  overscroll-behavior: contain;
  padding: var(--space-5);
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
  scrollbar-width: thin;
  scrollbar-color: var(--border) transparent;
}

.row {
  display: flex;
  gap: var(--space-3);
  align-items: flex-start;
}

.row.user {
  flex-direction: row;
  justify-content: flex-end;
}

.avatar.ai {
  background: var(--brand-600);
  color: var(--text-on-brand);
  flex: 0 0 30px;
}

.avatar.user {
  background: var(--surface-sunken);
  color: var(--text-muted);
  flex: 0 0 30px;
  border: 1px solid var(--border);
  font-size: var(--text-sm);
  font-weight: 600;
}

.bubble-wrap {
  max-width: 78%;
  min-width: 0;
}

.bubble {
  padding: var(--space-3) var(--space-4);
  border-radius: var(--radius-md);
  font-size: var(--text-base);
  line-height: 1.8;
  word-break: break-word;
}

.bubble.ai {
  background: var(--surface);
  border: 1px solid var(--border);
  border-top-left-radius: var(--radius-sm);
  box-shadow: var(--shadow-xs);
}

.bubble.user {
  background: var(--brand-600);
  color: var(--text-on-brand);
  border-top-right-radius: var(--radius-sm);
  white-space: pre-wrap;
}

/* 打字指示 */
.typing {
  display: inline-flex;
  gap: 4px;
  align-items: center;
  height: 1.2em;
}

.typing i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--text-faint);
  animation: blink 1.2s infinite ease-in-out;
}

.typing i:nth-child(2) {
  animation-delay: 0.15s;
}
.typing i:nth-child(3) {
  animation-delay: 0.3s;
}

@keyframes blink {
  0%,
  80%,
  100% {
    opacity: 0.25;
    transform: translateY(0);
  }
  40% {
    opacity: 1;
    transform: translateY(-2px);
  }
}

/* 空态：引导启动 */
.empty-start {
  margin: auto;
  max-width: 460px;
  text-align: center;
  padding: var(--space-6) var(--space-4);
}

.es-icon {
  width: 52px;
  height: 52px;
  margin: 0 auto var(--space-4);
  border-radius: var(--radius-md);
  display: grid;
  place-items: center;
  background: var(--grad-brand-soft);
  border: 1px solid var(--brand-100);
  color: var(--brand-700);
}

.es-title {
  margin: 0 0 var(--space-2);
  font-size: var(--text-md);
  font-weight: 650;
  color: var(--text-primary);
}

.es-desc {
  margin: 0 0 var(--space-5);
  font-size: var(--text-sm);
  line-height: 1.75;
  color: var(--text-tertiary);
}

.es-btn {
  margin-bottom: var(--space-6);
}

.es-steps {
  display: flex;
  justify-content: center;
  gap: var(--space-4);
  margin-bottom: var(--space-6);
  flex-wrap: wrap;
}

.es-step {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: var(--text-xs);
  color: var(--text-tertiary);
}

.es-step .n {
  width: 16px;
  height: 16px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  background: var(--bg-subtle);
  border: 1px solid var(--border-subtle);
  font-size: 10px;
  font-weight: 700;
  color: var(--text-tertiary);
}

.es-examples {
  padding-top: var(--space-4);
  border-top: 1px solid var(--border-subtle);
}

.ex-hint {
  margin: 0 0 var(--space-2);
  font-size: var(--text-xs);
  color: var(--text-tertiary);
}

.ex-list {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
  justify-content: center;
}

.ex-chip {
  padding: 6px 12px;
  border: 1px solid var(--border);
  border-radius: var(--radius-full);
  background: var(--surface);
  color: var(--text-muted);
  font-size: var(--text-sm);
  cursor: pointer;
  transition: all var(--dur) var(--ease);
}

.ex-chip:hover {
  border-color: var(--brand-400);
  color: var(--brand-700);
  background: var(--brand-50);
}

/* 消息元信息 */
.meta {
  display: flex;
  align-items: center;
  gap: 5px;
  margin-top: 5px;
  padding: 0 4px;
  font-size: var(--text-xs);
  color: var(--text-faint);
}

.row.user .meta {
  justify-content: flex-end;
}

.who {
  font-weight: 500;
}

.dot-sep {
  color: var(--border-strong);
}

/* 消息进入动效 */
.msg-enter-active {
  transition: opacity var(--dur-slow) var(--ease-out), transform var(--dur-slow) var(--ease-out);
}

.msg-enter-from {
  opacity: 0;
  transform: translateY(8px);
}

/* 思考条 */
.notice-bar {
  display: flex;
  align-items: center;
  padding: var(--space-2) var(--space-5);
  border-top: 1px solid var(--border);
  background: var(--surface-raised);
}

/* 输入区 */
.composer {
  display: flex;
  gap: var(--space-3);
  align-items: flex-end;
  padding: var(--space-4) var(--space-5);
  border-top: 1px solid var(--border);
  background: var(--surface);
}

.send {
  flex: 0 0 auto;
  height: 40px;
  background: var(--grad-brand) !important;
  border: none !important;
  box-shadow: var(--shadow-brand);
  transition: all var(--dur) var(--ease);
}

.send:hover:not(.n-button--disabled) {
  filter: brightness(1.08);
  transform: translateY(-1px);
}

.send:active:not(.n-button--disabled) {
  transform: translateY(0);
}

@media (max-height: 720px) {
  .empty-start {
    padding: var(--space-4);
    gap: var(--space-2);
  }
  .es-steps,
  .es-examples {
    display: none;
  }
}

@media (max-width: 640px) {
  .bubble-wrap {
    max-width: 88%;
  }
  .list {
    padding: var(--space-4);
  }
}
</style>
