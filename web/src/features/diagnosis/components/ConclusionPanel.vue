<!-- 右侧结论面板：阶段 / 候选 / 已确认 / 七段式 / 免责 -->
<template>
  <aside class="panel">
    <header class="panel-head">
      <span class="title">当前判断</span>
      <n-tag :type="stageTag" size="small" round>{{ stageLabel }}</n-tag>
    </header>

    <div class="panel-body">
      <!-- 无数据空态 -->
      <div v-if="!impression" class="empty">
        <div class="empty-art">
          <svg viewBox="0 0 80 80" class="empty-svg" aria-hidden="true">
            <defs>
              <linearGradient id="emptyGrad" x1="0" y1="0" x2="1" y2="1">
                <stop offset="0%" stop-color="var(--brand-400)" />
                <stop offset="100%" stop-color="var(--brand-700)" />
              </linearGradient>
            </defs>
            <circle cx="40" cy="40" r="30" fill="none" stroke="var(--border)" stroke-width="2" />
            <circle
              cx="40"
              cy="40"
              r="30"
              fill="none"
              stroke="url(#emptyGrad)"
              stroke-width="2"
              stroke-linecap="round"
              pathLength="100"
              stroke-dasharray="26 100"
              transform="rotate(-90 40 40)"
            />
            <path
              d="M28 46 L36 34 L44 42 L52 30"
              fill="none"
              stroke="url(#emptyGrad)"
              stroke-width="2.6"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
            <circle cx="52" cy="30" r="3" fill="var(--brand-500)" />
          </svg>
        </div>
        <p class="empty-title">等待问诊开始</p>
        <p class="empty-desc">建档并描述症状后<br />这里会显示倾向方向、候选疾病与处置建议</p>
      </div>

      <template v-else>
        <!-- 阶段进度：阶梯式 -->
        <div class="stages">
          <div
            v-for="(s, i) in STAGES"
            :key="i"
            :class="['stage-item', { done: (stage ?? -1) >= i, current: stage === i }]"
          >
            <div class="stage-line" v-if="i > 0" />
            <span class="stage-node">
              <n-icon v-if="(stage ?? -1) > i" :size="10"><CheckmarkOutline /></n-icon>
            </span>
            <span class="stage-name">{{ s }}</span>
          </div>
        </div>

        <!-- 倾向方向 -->
        <div v-if="impression.direction" class="block">
          <div class="block-label">倾向方向</div>
          <div class="direction">{{ impression.direction }}</div>
        </div>

        <!-- 候选：环形分数 -->
        <div v-if="topList.length" class="block">
          <div class="block-label">候选疾病（{{ topList.length }}）</div>
          <div class="cands">
            <div v-for="(c, i) in topList" :key="c.disease_id" class="cand" :class="{ lead: i === 0 }">
              <svg class="ring" viewBox="0 0 40 40" :aria-label="`匹配度 ${pct(c)}%`">
                <circle class="ring-bg" cx="20" cy="20" r="16" />
                <circle
                  class="ring-fg"
                  cx="20"
                  cy="20"
                  r="16"
                  pathLength="100"
                  :stroke-dasharray="`${pct(c)} 100`"
                  :stroke="gradeColor(c.grade)"
                />
              </svg>
              <span class="ring-score tabular">{{ c.score }}</span>

              <div class="cand-main">
                <div class="cand-top">
                  <span class="name">{{ c.disease_name }}</span>
                  <n-tag :type="gradeTag(c.grade)" size="tiny" round :bordered="false">
                    {{ gradeText(c.grade) }}
                  </n-tag>
                </div>
                <div class="cand-meta">
                  <span v-if="c.threshold" class="th">阈值 {{ c.threshold }}</span>
                  <span class="th-sep" v-if="c.threshold">·</span>
                  <span class="th">匹配 {{ pct(c) }}%</span>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- 已确认 -->
        <div v-if="impression.confirmed_evidence?.length" class="block">
          <div class="block-label">已确认（{{ impression.confirmed_evidence.length }}）</div>
          <div class="chips">
            <n-tag v-for="s in impression.confirmed_evidence" :key="s" size="small" :bordered="false" type="success">
              {{ s }}
            </n-tag>
          </div>
        </div>

        <!-- 待补充：可点击填入输入框 -->
        <div v-if="impression.missing_critical?.length" class="block">
          <div class="block-label">待补充（点击追问）</div>
          <div class="chips">
            <button
              v-for="s in impression.missing_critical"
              :key="s"
              type="button"
              class="ask-chip"
              @click="$emit('ask', s)"
            >
              + {{ s }}
            </button>
          </div>
        </div>

        <!-- 建议 -->
        <div v-if="impression.advice?.length" class="block">
          <div class="block-label">建议</div>
          <ul class="advice">
            <li v-for="a in impression.advice" :key="a">{{ a }}</li>
          </ul>
        </div>

        <!-- 七段式 -->
        <div v-if="hasSections" class="block">
          <div class="block-label">结论详情</div>
          <SectionList :sections="sections" />
        </div>
      </template>
    </div>

    <!-- 免责常驻置底 -->
    <footer v-if="impression?.disclaimer" class="disclaimer">
      <n-icon :size="14"><AlertCircleOutline /></n-icon>
      <span>{{ impression.disclaimer }}</span>
    </footer>
  </aside>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { AnalyticsOutline, AlertCircleOutline, CheckmarkOutline } from '@vicons/ionicons5'
import SectionList from '@/components/ui/SectionList.vue'
import type { Candidate, Impression } from '@/lib/api/consultation'
import { palette } from '@/design/tokens'
import { useTheme } from '@/design/useTheme'

const props = defineProps<{
  impression: Impression | null
  sections: Record<string, string>
}>()

defineEmits<{ ask: [string] }>()

const { mode } = useTheme()
const p = computed(() => palette[mode.value])

const STAGES = ['方向级', '候选级', '结论级']

const stage = computed(() => props.impression?.stage ?? null)
const stageLabel = computed(() => (stage.value === null ? '待开始' : STAGES[stage.value] ?? '—'))
const stageTag = computed(() => (stage.value === 2 ? 'success' : stage.value === 1 ? 'warning' : 'default'))
const topList = computed(() => props.impression?.top ?? [])
const hasSections = computed(() => Object.values(props.sections).some(Boolean))

/** 分数相对阈值（或满分 60）的百分比，用于进度条 */
function pct(c: Candidate) {
  const base = c.threshold || 60
  return Math.max(4, Math.min(100, Math.round((c.score / base) * 100)))
}

function gradeColor(grade?: string) {
  if (grade === 'high') return p.value.success
  if (grade === 'medium') return p.value.warning
  if (grade === 'low') return p.value.textFaint
  return p.value.brand[600]
}

const gradeText = (g?: string) => ({ high: '较高', medium: '中等', low: '较低' })[g || ''] || '待定'
const gradeTag = (g?: string) =>
  ({ high: 'success', medium: 'warning', low: 'default' })[g || ''] || 'default'
</script>

<style scoped>
.panel {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
  overflow: hidden;
}

.panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: var(--space-4) var(--space-4) var(--space-3);
  border-bottom: 1px solid var(--border);
}

.title {
  font-size: var(--text-base);
  font-weight: 600;
  color: var(--text);
}

.panel-body {
  flex: 1;
  overflow-y: auto;
  padding: var(--space-4);
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}

/* 空态 */
.empty {
  margin: auto;
  text-align: center;
  padding: var(--space-6) var(--space-4);
}

.empty-art {
  margin-bottom: var(--space-4);
}

.empty-svg {
  width: 84px;
  height: 84px;
  opacity: 0.9;
}

.empty-title {
  margin: 0 0 var(--space-2);
  font-size: var(--text-base);
  font-weight: 600;
  color: var(--text-muted);
}

.empty-desc {
  margin: 0;
  font-size: var(--text-sm);
  line-height: 1.9;
  color: var(--text-faint);
}

/* 阶段进度：阶梯式 */
.stages {
  display: flex;
  align-items: flex-start;
}

.stage-item {
  flex: 1;
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
}

.stage-line {
  position: absolute;
  top: 6px;
  right: 50%;
  width: 100%;
  height: 2px;
  background: var(--border);
  transition: background var(--dur-slow) var(--ease);
}

.stage-item.done .stage-line {
  background: var(--brand-400);
}

.stage-node {
  position: relative;
  z-index: 1;
  width: 14px;
  height: 14px;
  border-radius: 50%;
  background: var(--surface);
  border: 2px solid var(--border-strong);
  display: grid;
  place-items: center;
  color: var(--text-on-brand);
  transition: all var(--dur-slow) var(--ease-out);
}

.stage-item.done .stage-node {
  background: var(--brand-600);
  border-color: var(--brand-600);
}

.stage-item.current .stage-node {
  box-shadow: 0 0 0 4px var(--brand-100);
  transform: scale(1.15);
}

.stage-name {
  font-size: var(--text-xs);
  color: var(--text-faint);
  transition: color var(--dur) var(--ease);
}

.stage-item.done .stage-name {
  color: var(--brand-700);
  font-weight: 600;
}

/* 通用块 */
.block {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.block-label {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--text-faint);
  letter-spacing: 0.02em;
}

.direction {
  font-size: var(--text-base);
  font-weight: 600;
  color: var(--text);
  padding: var(--space-3);
  border-radius: var(--radius-sm);
  background: var(--brand-50);
  border-left: 3px solid var(--brand-500);
}

/* 候选：环形分数 */
.cands {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.cand {
  position: relative;
  display: flex;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-3);
  border-radius: var(--radius-sm);
  border: 1px solid var(--border);
  background: var(--surface);
  transition: all var(--dur) var(--ease-out);
}

.cand:hover {
  border-color: var(--brand-300);
  box-shadow: var(--shadow-2);
  transform: translateY(-1px);
}

.cand.lead {
  border-color: var(--brand-200);
  background: var(--brand-50);
}

.ring {
  width: 40px;
  height: 40px;
  flex: 0 0 40px;
  transform: rotate(-90deg);
}

.ring-bg {
  fill: none;
  stroke: var(--border);
  stroke-width: 4;
}

.ring-fg {
  fill: none;
  stroke-width: 4;
  stroke-linecap: round;
  transition: stroke-dasharray var(--dur-slow) var(--ease-out);
}

.ring-score {
  position: absolute;
  left: calc(var(--space-3) + 20px);
  width: 40px;
  text-align: center;
  font-size: var(--text-xs);
  font-weight: 700;
  color: var(--text);
  pointer-events: none;
}

.cand-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.cand-top {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  font-size: var(--text-sm);
}

.name {
  flex: 1;
  font-weight: 600;
  color: var(--text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cand-meta {
  display: flex;
  align-items: center;
  gap: 6px;
}

.th {
  font-size: var(--text-xs);
  color: var(--text-faint);
}

.th-sep {
  color: var(--border-strong);
  font-size: var(--text-xs);
}

/* chips */
.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.ask-chip {
  padding: 3px 10px;
  border: 1px dashed var(--border-strong);
  border-radius: var(--radius-full);
  background: transparent;
  color: var(--text-muted);
  font-size: var(--text-xs);
  cursor: pointer;
  transition: all var(--dur) var(--ease);
}

.ask-chip:hover {
  border-color: var(--brand-500);
  border-style: solid;
  color: var(--brand-700);
  background: var(--brand-50);
}

.advice {
  margin: 0;
  padding-left: 18px;
  font-size: var(--text-sm);
  line-height: 1.75;
  color: var(--text-muted);
}

/* 免责 */
.disclaimer {
  display: flex;
  gap: var(--space-2);
  align-items: flex-start;
  padding: var(--space-3) var(--space-4);
  border-top: 1px solid var(--border);
  background: var(--warning-bg);
  font-size: var(--text-xs);
  line-height: 1.6;
  color: var(--warning);
}
</style>
