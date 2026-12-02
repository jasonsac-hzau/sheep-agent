<!-- 气泡内思考过程：参考 DeepSeek Harness 的 ReasoningRow（行内披露 + 流式摘要） -->
<template>
  <div :class="['inline-think', { live, open: !collapsed }]">
    <button type="button" class="it-head" @click="$emit('toggle')">
      <n-icon :size="14" class="it-icon"><PulseOutline /></n-icon>
      <span class="it-title">思考过程</span>
      <span class="it-meta">{{ metaText }}</span>
      <span v-if="live" class="live-dot" />
      <n-icon :size="13" class="it-chev"><ChevronForwardOutline /></n-icon>
    </button>

    <div v-if="!collapsed" class="it-body">
      <ol v-if="steps.length" class="timeline">
        <li v-for="(s, i) in steps" :key="i" :class="['tl-item', s.status]">
          <span class="tl-dot" />
          <div class="tl-main">
            <div class="tl-row">
              <span class="tl-step">{{ s.step }}</span>
              <span class="tl-action">{{ actionLabel(s.action) }}</span>
              <n-tag v-if="s.source" size="tiny" :bordered="false"
                     :type="s.source === 'llm' ? 'info' : 'default'">
                {{ sourceLabel(s.source) }}
              </n-tag>
              <span v-if="s.status === 'running'" class="live-dot" />
              <span v-if="s.duration_ms !== undefined" class="tl-ms tabular">
                {{ fmt(s.duration_ms) }}
              </span>
            </div>
            <div v-if="s.reason" class="tl-reason">{{ s.reason }}</div>
            <div v-if="s.reasoning" class="tl-think" :title="s.reasoning">
              {{ s.reasoning }}
            </div>
            <div v-if="s.tool" class="tl-tool">
              <span class="tool-name">{{ s.tool }}</span>
              <span v-if="s.args" class="tool-args">{{ s.args }}</span>
              <span v-if="s.summary" class="tool-sum">· {{ s.summary }}</span>
            </div>
            <div v-else-if="s.summary" class="tl-tool">↳ {{ s.summary }}</div>
          </div>
        </li>
      </ol>

      <div v-if="reasoning" class="reasoning">
        <div class="sec-label">模型推理（生成过程原文）</div>
        <div ref="rsBox" class="rs-box">{{ reasoning }}</div>
      </div>

      <div v-if="!steps.length && !reasoning" class="it-empty">正在准备…</div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { ChevronForwardOutline, PulseOutline } from '@vicons/ionicons5'
import type { ThinkingStep } from '@/lib/sse'

const props = defineProps<{
  steps: ThinkingStep[]
  reasoning: string
  live: boolean
  collapsed: boolean
}>()

defineEmits<{ toggle: [] }>()

const ACTION_LABEL: Record<string, string> = {
  parse_case: '解析病例',
  check_red_flags: '烈性病拦截',
  resolve_terms: '术语对齐',
  resolve_route: '路由定池',
  score: '池内打分',
  decide: '阈值判定',
  discriminate: '追问选择',
  finalize: '生成结论',
  get_profile: '读取疾病画像',
  llm_polish: '模型润色',
  llm_plan: '模型规划',
  align_symptoms: '解析原话',
  search_nodes: '检索图谱节点',
  confirm_findings: '写入病例',
  get_state: '汇总状态',
  list_groups: '路由候选组',
  score_candidates: '候选计分',
  suggest_questions: '选择追问',
  submit_turn: '提交分级',
  agent_fallback: '回退规则引擎',
}

const SOURCE_LABEL: Record<string, string> = {
  text: '原文',
  graph: '图谱',
  rule: '规则',
  template: '模板',
  llm: '模型',
  tool: '工具',
  answer: '回答',
}

const rsBox = ref<HTMLElement | null>(null)

const actionLabel = (a: string) => ACTION_LABEL[a] || a
const sourceLabel = (s: string) => SOURCE_LABEL[s] || s

const totalMs = computed(() =>
  Math.round(props.steps.reduce((sum, s) => sum + (s.duration_ms || 0), 0)),
)

const metaText = computed(() => {
  if (!props.steps.length) return props.live ? '准备中…' : ''
  if (props.live) {
    const last = props.steps[props.steps.length - 1]
    return `${props.steps.length} 步 · ${actionLabel(last.action)}…`
  }
  return `${props.steps.length} 步 · ${fmt(totalMs.value)}`
})

function fmt(ms: number): string {
  if (ms < 1) return '<1ms'
  if (ms < 1000) return `${Math.round(ms)}ms`
  return `${(ms / 1000).toFixed(1)}s`
}

// 推理原文跟随滚动，只在运行中生效
watch(
  () => props.reasoning,
  async () => {
    if (!props.live || props.collapsed) return
    await nextTick()
    const el = rsBox.value
    if (el) el.scrollTop = el.scrollHeight
  },
)
</script>

<style scoped>
.inline-think {
  margin-bottom: var(--space-2);
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
  background: var(--surface-sunken);
  overflow: hidden;
}

.it-head {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  width: 100%;
  padding: 6px var(--space-3);
  border: 0;
  background: transparent;
  cursor: pointer;
  color: var(--text-muted);
  font-size: var(--text-xs);
  text-align: left;
}

.it-head:hover {
  background: var(--surface-hover, rgba(0, 0, 0, 0.03));
}

.it-icon {
  color: var(--brand-500);
}

.it-title {
  font-weight: 600;
  color: var(--text);
}

.it-meta {
  color: var(--text-faint);
  font-variant-numeric: tabular-nums;
}

.it-chev {
  margin-left: auto;
  color: var(--text-faint);
  transition: transform 0.18s ease;
}

.inline-think.open .it-chev {
  transform: rotate(90deg);
}

.it-body {
  padding: 0 var(--space-3) var(--space-3);
}

.timeline {
  list-style: none;
  margin: 0;
  padding: 2px 0 0 var(--space-2);
  border-left: 1px solid var(--border);
}

.tl-item {
  position: relative;
  padding: 0 0 var(--space-2) var(--space-3);
}

.tl-dot {
  position: absolute;
  left: calc(-1 * var(--space-2) - 3px);
  top: 6px;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--brand-500);
}

.tl-item.running .tl-dot {
  background: var(--warning, #f59e0b);
}

.tl-item.error .tl-dot {
  background: var(--danger-500, #dc2626);
}

.tl-row {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  flex-wrap: wrap;
}

.tl-step {
  font-size: 11px;
  color: var(--text-faint);
  font-variant-numeric: tabular-nums;
}

.tl-action {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--text);
}

.tl-ms {
  margin-left: auto;
  font-size: 11px;
  color: var(--text-faint);
}

.tl-think {
  margin-top: 2px;
  padding-left: 6px;
  border-left: 2px solid var(--border);
  font-size: 11px;
  color: var(--text-faint);
  line-height: 1.55;
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.tl-reason {
  margin-top: 1px;
  font-size: 11px;
  color: var(--text-muted);
  line-height: 1.55;
}

.tl-tool {
  margin-top: 2px;
  font-size: 11px;
  color: var(--text-faint);
  line-height: 1.55;
  word-break: break-all;
}

.tool-name {
  padding: 0 4px;
  border-radius: var(--radius-sm);
  background: var(--surface);
  font-family: var(--font-mono, ui-monospace, monospace);
}

.tool-args {
  margin-left: 5px;
  font-family: var(--font-mono, ui-monospace, monospace);
  opacity: 0.8;
}

.live-dot {
  display: inline-block;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--warning, #f59e0b);
  animation: blink 1s ease-in-out infinite;
}

@keyframes blink {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.25; }
}

.reasoning {
  margin-top: var(--space-2);
}

.sec-label {
  font-size: 11px;
  color: var(--text-faint);
  margin-bottom: 4px;
}

.rs-box {
  max-height: 180px;
  overflow-y: auto;
  padding: var(--space-2);
  border-radius: var(--radius-sm);
  background: var(--surface);
  font-size: 11px;
  line-height: 1.6;
  color: var(--text-muted);
  white-space: pre-wrap;
  word-break: break-word;
}

.it-empty {
  padding-top: 4px;
  font-size: 11px;
  color: var(--text-faint);
}
</style>
