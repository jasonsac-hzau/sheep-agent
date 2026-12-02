<!-- 思考抽屉：动作轨迹（含耗时/工具）+ 事件 + 模型推理 -->
<template>
  <n-drawer :show="show" :width="460" placement="right" @update:show="$emit('update:show', $event)">
    <n-drawer-content closable>
      <template #header>
        <div class="drawer-head">
          <span>思考过程</span>
          <n-tag v-if="sending" size="small" type="success" round>推理中</n-tag>
          <span v-if="totalMs" class="total tabular">共 {{ fmt(totalMs) }}</span>
        </div>
      </template>

      <div class="drawer-body">
        <!-- 动作轨迹 -->
        <section v-if="steps.length" class="traces">
          <div class="sec-label">动作轨迹（{{ steps.length }}）</div>
          <ol class="timeline">
            <li v-for="(s, i) in steps" :key="i" :class="['tl-item', s.status]">
              <span class="tl-dot" />
              <div class="tl-main">
                <div class="tl-row">
                  <span class="tl-step">{{ s.step }}</span>
                  <span class="tl-action">{{ actionLabel(s.action) }}</span>
                  <n-tag
                    v-if="s.source"
                    size="tiny"
                    :bordered="false"
                    :type="s.source === 'llm' ? 'info' : 'default'"
                  >
                    {{ sourceLabel(s.source) }}
                  </n-tag>
                  <span v-if="s.status === 'running'" class="live-dot" />
                  <span v-if="s.duration_ms !== undefined" class="tl-ms tabular">
                    {{ fmt(s.duration_ms) }}
                  </span>
                </div>
                <div v-if="s.reason" class="tl-reason">{{ s.reason }}</div>
                <div v-if="s.tool" class="tl-tool">
                  <span class="tool-name">{{ s.tool }}</span>
                  <span v-if="s.args" class="tool-args">{{ s.args }}</span>
                  <span v-if="s.summary" class="tool-sum">· {{ s.summary }}</span>
                </div>
                <div v-else-if="s.summary" class="tl-tool">↳ {{ s.summary }}</div>
              </div>
            </li>
          </ol>
        </section>

        <!-- 事件流 -->
        <section v-if="thinking.length" class="events">
          <div class="sec-label">事件（{{ thinking.length }}）</div>
          <div v-for="(t, i) in thinking" :key="i" class="ev-line">{{ t }}</div>
        </section>

        <!-- 模型推理 -->
        <section v-if="reasoning" class="reasoning">
          <div class="sec-label">模型推理（生成过程原文）</div>
          <div ref="rsBox" class="rs-box">{{ reasoning }}</div>
        </section>

        <n-empty
          v-if="!steps.length && !thinking.length && !reasoning"
          description="暂无思考记录"
          class="empty"
        />
      </div>
    </n-drawer-content>
  </n-drawer>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import type { ThinkingStep } from '@/lib/sse'

const props = defineProps<{
  show: boolean
  steps: ThinkingStep[]
  thinking: string[]
  reasoning: string
  sending: boolean
}>()

defineEmits<{ 'update:show': [boolean] }>()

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
}

const actionLabel = (a: string) => ACTION_LABEL[a] || a
const sourceLabel = (s: string) => SOURCE_LABEL[s] || s

const totalMs = computed(() =>
  Math.round(props.steps.reduce((sum, s) => sum + (s.duration_ms || 0), 0)),
)

function fmt(ms: number): string {
  if (ms < 1) return '<1ms'
  if (ms < 1000) return `${Math.round(ms)}ms`
  return `${(ms / 1000).toFixed(1)}s`
}

const rsBox = ref<HTMLElement | null>(null)

function scrollToBottom() {
  nextTick(() => {
    const el = rsBox.value
    if (el) el.scrollTop = el.scrollHeight
  })
}

watch(() => props.reasoning, scrollToBottom)
watch(() => props.steps.length, scrollToBottom)
watch(() => props.show, (open) => open && scrollToBottom())
</script>

<style scoped>
.drawer-head {
  display: flex;
  align-items: center;
  gap: var(--space-3);
}

.total {
  font-size: var(--text-xs);
  color: var(--text-faint);
}

.drawer-body {
  display: flex;
  flex-direction: column;
  gap: var(--space-5);
}

.sec-label {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--text-faint);
  margin-bottom: var(--space-2);
  letter-spacing: 0.02em;
}

/* 时间线 */
.timeline {
  list-style: none;
  margin: 0;
  padding: 0 0 0 var(--space-3);
  border-left: 1px solid var(--border);
}

.tl-item {
  position: relative;
  padding: 0 0 var(--space-3) var(--space-3);
}

.tl-dot {
  position: absolute;
  left: calc(-1 * var(--space-3) - 4px);
  top: 5px;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--brand-500);
  box-shadow: 0 0 0 3px var(--brand-50);
}

.tl-item.running .tl-dot {
  background: var(--warning, #f59e0b);
  box-shadow: 0 0 0 3px rgba(245, 158, 11, 0.18);
}

.tl-row {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  flex-wrap: wrap;
}

.tl-step {
  font-size: var(--text-xs);
  color: var(--text-faint);
  font-variant-numeric: tabular-nums;
}

.tl-action {
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--text);
}

.tl-ms {
  margin-left: auto;
  font-size: var(--text-xs);
  color: var(--text-faint);
}

.live-dot {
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

.tl-reason {
  margin-top: 2px;
  font-size: var(--text-xs);
  color: var(--text-muted);
  line-height: 1.6;
}

.tool-args {
  margin-left: 6px;
  font-family: var(--font-mono, monospace);
  font-size: 11px;
  color: var(--muted-foreground);
  opacity: 0.85;
}

.tl-tool {
  margin-top: 3px;
  font-size: var(--text-xs);
  color: var(--text-faint);
  line-height: 1.6;
}

.tool-name {
  padding: 0 5px;
  border-radius: var(--radius-sm);
  background: var(--surface-sunken);
  font-family: var(--font-mono, ui-monospace, monospace);
}

.tool-sum {
  margin-left: 4px;
}

/* 事件行 */
.ev-line {
  font-size: var(--text-sm);
  line-height: 1.75;
  color: var(--text-muted);
  padding: 2px 0;
}

/* 推理块 */
.rs-box {
  padding: var(--space-3);
  border-radius: var(--radius-sm);
  background: var(--surface-raised);
  border-left: 3px solid var(--brand-400);
  font-size: var(--text-sm);
  line-height: 1.85;
  color: var(--text-muted);
  white-space: pre-wrap;
  max-height: 360px;
  overflow-y: auto;
}

.empty {
  margin-top: var(--space-8);
}
</style>
