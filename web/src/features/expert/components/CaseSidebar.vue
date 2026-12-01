<!-- 左栏：检索 + 已评过滤 + 病历列表 -->
<template>
  <aside class="side">
    <div class="side-head">
      <n-input
        :value="keyword"
        placeholder="羊号 / 病历号"
        clearable
        size="small"
        @update:value="(v: string) => emit('update:keyword', v)"
        @keyup.enter="emit('search')"
      >
        <template #prefix><n-icon><SearchOutline /></n-icon></template>
      </n-input>
      <n-select
        :value="feedbackFilter"
        :options="FEEDBACK_OPTIONS"
        size="small"
        placeholder="全部"
        clearable
        @update:value="onFilter"
      />
    </div>

    <n-scrollbar class="side-list">
      <n-spin :show="loading">
        <button
          v-for="c in cases"
          :key="c.id"
          type="button"
          :class="['case', { active: currentId === c.id }]"
          @click="emit('select', c.id)"
        >
          <div class="case-top">
            <span class="case-sheep">{{ c.sheepId || '未填羊号' }}</span>
            <n-tag v-if="c.rating" size="tiny" type="success" round :bordered="false">
              已评 {{ c.rating }}
            </n-tag>
            <n-tag v-else size="tiny" round :bordered="false">未评</n-tag>
          </div>
          <div class="case-diag">{{ c.aiSummaryDiagnosis || '未知' }}</div>
          <div class="case-foot">
            <span class="mono">{{ c.diagnosisNo }}</span>
            <!-- 后端 treatmentCount 目前语义是症状数 -->
            <span class="tabular">{{ c.treatmentCount ?? 0 }} 项症状</span>
          </div>
          <div class="case-time tabular">{{ c.createdAt }}</div>
        </button>
        <n-empty
          v-if="!loading && !cases.length"
          description="没有匹配的病历"
          size="small"
          class="empty"
        />
      </n-spin>
    </n-scrollbar>
  </aside>
</template>

<script setup lang="ts">
import { SearchOutline } from '@vicons/ionicons5'
import type { CaseSummary } from '@/lib/api/expert'

defineProps<{
  keyword: string
  feedbackFilter: string | null
  cases: CaseSummary[]
  loading: boolean
  currentId: number | null
}>()

const emit = defineEmits<{
  'update:keyword': [string]
  'update:feedbackFilter': [string | null]
  search: []
  select: [number]
}>()

const FEEDBACK_OPTIONS = [
  { label: '已评价', value: 'rated' },
  { label: '未评价', value: 'unrated' },
]

function onFilter(v: string | null) {
  emit('update:feedbackFilter', v)
  emit('search')
}
</script>

<style scoped>
.side {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  min-height: 0;
}

.side-head {
  display: flex;
  gap: var(--space-2);
}

.side-list {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.case {
  width: 100%;
  text-align: left;
  padding: var(--space-3);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  background: var(--surface);
  cursor: pointer;
  margin-bottom: var(--space-2);
  transition: all var(--dur) var(--ease-out);
}

.case:hover {
  border-color: var(--brand-300);
  box-shadow: var(--shadow-2);
  transform: translateY(-1px);
}

.case.active {
  border-color: var(--brand-500);
  background: var(--brand-50);
  box-shadow: var(--shadow-2);
}

.case-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 4px;
}

.case-sheep {
  font-weight: 700;
  font-size: var(--text-base);
  color: var(--text);
}

.case-diag {
  font-size: var(--text-sm);
  color: var(--text-muted);
  margin-bottom: 6px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.case-foot {
  display: flex;
  justify-content: space-between;
  font-size: var(--text-xs);
  color: var(--text-faint);
}

.case-time {
  margin-top: 2px;
  font-size: var(--text-xs);
  color: var(--text-faint);
}

.mono {
  font-variant-numeric: tabular-nums;
}

.empty {
  padding: var(--space-6) 0;
}

@media (max-width: 1024px) {
  .side-list {
    max-height: 220px;
  }
}
</style>
