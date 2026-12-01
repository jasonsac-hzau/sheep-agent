<!-- 问诊回放抽屉：对话 + 病历七段 -->
<template>
  <n-drawer :show="show" :width="680" placement="right" @update:show="$emit('update:show', $event)">
    <n-drawer-content closable :title="title">
      <div v-if="detail" class="replay">
        <!-- 概要 -->
        <div class="summary">
          <div v-for="row in summaryRows" :key="row.label" class="sum-item">
            <span class="sum-label">{{ row.label }}</span>
            <span class="sum-value" :class="{ mono: row.mono }">{{ row.value || '—' }}</span>
          </div>
        </div>

        <n-tabs v-model:value="tab" type="segment" animated @update:value="onTab">
          <!-- 对话回放 -->
          <n-tab-pane name="turns" :tab="`对话回放${detail.turns?.length ? ` (${detail.turns.length})` : ''}`">
            <div class="turns">
              <div v-for="t in detail.turns" :key="t.turn_no" class="turn">
                <div class="turn-head">
                  <span class="turn-no">第 {{ t.turn_no }} 轮</span>
                  <span class="turn-time tabular">{{ t.created_at }}</span>
                </div>
                <div class="msg user">
                  <span class="who">报诊人</span>
                  <p>{{ t.user_text }}</p>
                </div>
                <div class="msg ai">
                  <span class="who">诊断助手</span>
                  <MarkdownView :text="t.ai_text" />
                </div>
              </div>
              <n-empty v-if="!detail.turns?.length" description="本次问诊没有对话记录" />
            </div>
          </n-tab-pane>

          <!-- 病历七段 -->
          <n-tab-pane label="病历详情" name="report">
            <div class="report">
              <template v-if="report">
                <n-alert
                  v-if="!report.ready"
                  type="info"
                  :bordered="false"
                  class="tip"
                  title="本次问诊尚未形成完整结论，以下为最后一轮问答原文"
                />
                <SectionList v-if="report.ready" :sections="report.sections || {}" />
                <pre v-else class="raw">{{ report.text }}</pre>
                <p class="disclaimer">{{ report.disclaimer }}</p>
              </template>
              <n-spin v-else-if="reportLoading" size="small" class="loading" />
              <n-empty v-else description="暂无病历信息" />
            </div>
          </n-tab-pane>
        </n-tabs>
      </div>

      <n-spin v-else size="small" class="loading" />
    </n-drawer-content>
  </n-drawer>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import MarkdownView from '@/components/ui/MarkdownView.vue'
import SectionList from '@/components/ui/SectionList.vue'
import { consultApi, type ReportPayload, type SessionDetail, type SessionSummary } from '@/lib/api/consultation'

const props = defineProps<{
  show: boolean
  session: SessionSummary | null
}>()

defineEmits<{ 'update:show': [boolean] }>()

const detail = ref<SessionDetail | null>(null)
const report = ref<ReportPayload | null>(null)
const reportLoading = ref(false)
const tab = ref('turns')

const title = computed(() =>
  props.session ? `问诊回放 · ${props.session.session_no}` : '问诊回放',
)

const STATUS_TEXT: Record<string, string> = {
  draft: '进行中',
  saved: '已保存',
  abandoned: '已放弃',
}

const summaryRows = computed(() => {
  const s = detail.value?.session
  if (!s) return []
  return [
    { label: '问诊编号', value: s.session_no, mono: true },
    { label: '羊号', value: s.sheep_id || '', mono: false },
    { label: '创建人', value: s.created_by_name || '', mono: false },
    { label: '轮数', value: String(s.turn_count ?? 0), mono: true },
    { label: '状态', value: STATUS_TEXT[s.status || ''] || s.status || '', mono: false },
    { label: '模式', value: s.run_mode || '', mono: true },
    { label: '开始时间', value: s.started_at || '', mono: true },
    { label: '结束时间', value: s.ended_at || '', mono: true },
  ]
})

async function load(sessionId: number) {
  detail.value = null
  report.value = null
  tab.value = 'turns'
  try {
    detail.value = await consultApi.detail(sessionId)
  } catch {
    detail.value = null
  }
}

async function loadReport() {
  const id = detail.value?.session?.id
  if (!id || report.value || reportLoading.value) return
  reportLoading.value = true
  try {
    report.value = await consultApi.report(id)
  } catch {
    report.value = null
  } finally {
    reportLoading.value = false
  }
}

function onTab(name: string) {
  if (name === 'report') loadReport()
}

defineExpose({ load })
</script>

<style scoped>
.replay {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}

/* 概要 */
.summary {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 1px;
  background: var(--border);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  overflow: hidden;
}

.sum-item {
  display: flex;
  justify-content: space-between;
  gap: var(--space-3);
  padding: var(--space-3);
  background: var(--surface);
  font-size: var(--text-sm);
}

.sum-label {
  color: var(--text-faint);
  flex: 0 0 auto;
}

.sum-value {
  color: var(--text);
  font-weight: 500;
  text-align: right;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.sum-value.mono {
  font-variant-numeric: tabular-nums;
}

/* 对话 */
.turns {
  display: flex;
  flex-direction: column;
  gap: var(--space-5);
}

.turn {
  padding: var(--space-4);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  background: var(--surface-raised);
}

.turn-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: var(--space-3);
  font-size: var(--text-xs);
  color: var(--text-faint);
}

.turn-no {
  font-weight: 600;
}

.msg {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin-bottom: var(--space-3);
}

.msg:last-child {
  margin-bottom: 0;
}

.who {
  font-size: var(--text-xs);
  color: var(--text-faint);
}

.msg p,
.msg :deep(.md) {
  margin: 0;
  padding: var(--space-3);
  border-radius: var(--radius-sm);
  font-size: var(--text-sm);
  line-height: 1.8;
}

.msg.user p {
  background: var(--brand-50);
  color: var(--text);
  white-space: pre-wrap;
}

.msg.ai :deep(.md) {
  background: var(--surface);
  border: 1px solid var(--border);
}

/* 病历 */
.report {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.tip {
  margin-bottom: 0;
}

.raw {
  margin: 0;
  padding: var(--space-4);
  border-radius: var(--radius-sm);
  background: var(--surface-raised);
  font-family: inherit;
  font-size: var(--text-sm);
  line-height: 1.8;
  white-space: pre-wrap;
  word-break: break-word;
}

.disclaimer {
  margin: 0;
  padding-top: var(--space-2);
  font-size: var(--text-xs);
  line-height: 1.6;
  color: var(--text-faint);
}

.loading {
  display: grid;
  place-items: center;
  padding: var(--space-10) 0;
}
</style>
