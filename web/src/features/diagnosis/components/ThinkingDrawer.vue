<!-- 思考抽屉：动作轨迹 + 事件 + 模型推理 -->
<template>
  <n-drawer :show="show" :width="420" placement="right" @update:show="$emit('update:show', $event)">
    <n-drawer-content closable>
      <template #header>
        <div class="drawer-head">
          <span>思考过程</span>
          <n-tag v-if="sending" size="small" type="success" round>推理中</n-tag>
        </div>
      </template>

      <div class="drawer-body">
        <!-- 动作轨迹 -->
        <section v-if="steps.length" class="traces">
          <div class="sec-label">动作轨迹（{{ steps.length }}）</div>
          <ol class="timeline">
            <li v-for="(s, i) in steps" :key="i" class="tl-item">
              <span class="tl-dot" />
              <div class="tl-main">
                <div class="tl-row">
                  <span class="tl-step">{{ s.step }}</span>
                  <span class="tl-action">{{ actionLabel(s.action) }}</span>
                  <n-tag v-if="s.source" size="tiny" :bordered="false" :type="s.source === 'llm' ? 'info' : 'default'">
                    {{ s.source }}
                  </n-tag>
                </div>
                <div v-if="s.reason" class="tl-reason">{{ s.reason }}</div>
                <div v-if="s.summary" class="tl-tool">↳ {{ s.summary }}</div>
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
          <div class="sec-label">模型推理</div>
          <div class="rs-box">{{ reasoning }}</div>
        </section>

        <n-empty v-if="!steps.length && !thinking.length && !reasoning" description="暂无思考记录" class="empty" />
      </div>
    </n-drawer-content>
  </n-drawer>
</template>

<script setup lang="ts">
import type { ThinkingStep } from '@/lib/sse'

defineProps<{
  show: boolean
  steps: ThinkingStep[]
  thinking: string[]
  reasoning: string
  sending: boolean
}>()

defineEmits<{ 'update:show': [boolean] }>()

const ACTION_LABEL: Record<string, string> = {
  ask_symptom: '追问症状',
  ask_slot: '追问信息',
  query_differential: '查鉴别库',
  query_treatment: '查治疗方案',
  request_exam: '建议检查',
  conclude: '给出结论',
  stop: '结束问诊',
  workflow: '按 SOP 推进',
  goto_sop: '跳转 SOP 节点',
}

const actionLabel = (a: string) => ACTION_LABEL[a] || a
</script>

<style scoped>
.drawer-head {
  display: flex;
  align-items: center;
  gap: var(--space-3);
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

.tl-reason {
  margin-top: 2px;
  font-size: var(--text-xs);
  color: var(--text-muted);
  line-height: 1.6;
}

.tl-tool {
  margin-top: 2px;
  font-size: var(--text-xs);
  color: var(--text-faint);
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
  max-height: 340px;
  overflow-y: auto;
}

.empty {
  margin-top: var(--space-8);
}
</style>
