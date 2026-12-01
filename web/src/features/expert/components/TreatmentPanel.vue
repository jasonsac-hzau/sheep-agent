<!-- 治疗记录：列表 + 新建/编辑/审核/删除入口 -->
<template>
  <div class="block">
    <div class="block-row">
      <div class="block-label">治疗记录（{{ treatments.length }}）</div>
      <n-button size="tiny" type="primary" @click="emit('create')">
        <template #icon><n-icon><AddOutline /></n-icon></template>
        新建治疗
      </n-button>
    </div>

    <div v-if="treatments.length" class="treats">
      <div v-for="t in treatments" :key="t.id" class="treat">
        <div class="treat-head">
          <n-tag size="tiny" round :bordered="false" :type="auditType(t.auditStatus)">
            {{ auditText(t.auditStatus) }}
          </n-tag>
          <span v-if="t.prescriptionName" class="presc">处方：{{ t.prescriptionName }}</span>
          <span class="tabular treat-time">{{ t.createdAt }}</span>
        </div>
        <p class="treat-body">{{ t.planContent || '（空）' }}</p>
        <div class="treat-foot">
          <span v-if="t.nextTreatmentDate" class="next tabular">
            下次 {{ t.nextTreatmentDate }}
          </span>
          <div class="treat-actions">
            <n-button
              v-if="t.auditStatus === 'pending'"
              size="tiny"
              type="success"
              text
              @click="emit('approve', t)"
            >
              通过
            </n-button>
            <n-button
              v-if="t.auditStatus === 'pending'"
              size="tiny"
              type="warning"
              text
              @click="emit('reject', t)"
            >
              驳回
            </n-button>
            <n-button size="tiny" text @click="emit('edit', t)">编辑</n-button>
            <n-button size="tiny" text type="error" @click="emit('remove', t)">删除</n-button>
          </div>
        </div>
      </div>
    </div>
    <n-empty v-else description="尚无治疗记录" size="small" class="empty-mini" />
  </div>
</template>

<script setup lang="ts">
import { AddOutline } from '@vicons/ionicons5'
import type { TreatmentItem } from '@/lib/api/expert'
import { auditText, auditType } from '../format'

defineProps<{ treatments: TreatmentItem[] }>()

const emit = defineEmits<{
  create: []
  edit: [TreatmentItem]
  approve: [TreatmentItem]
  reject: [TreatmentItem]
  remove: [TreatmentItem]
}>()
</script>

<style scoped>
.block {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.block-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.block-label {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--text-faint);
  letter-spacing: 0.02em;
}

.treats {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.treat {
  padding: var(--space-3);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  background: var(--surface-raised);
}

.treat-head {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  margin-bottom: var(--space-2);
  font-size: var(--text-xs);
  color: var(--text-faint);
}

.presc {
  color: var(--brand-700);
  font-weight: 500;
}

.treat-time {
  margin-left: auto;
}

.treat-body {
  margin: 0;
  font-size: var(--text-sm);
  line-height: 1.8;
  color: var(--text);
  white-space: pre-wrap;
}

.treat-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: var(--space-2);
}

.next {
  font-size: var(--text-xs);
  color: var(--warning);
}

.treat-actions {
  display: flex;
  gap: var(--space-2);
}

.empty-mini {
  padding: var(--space-6) 0;
}
</style>
