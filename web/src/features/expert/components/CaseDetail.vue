<!-- 右栏：病历详情（概要 / 治疗 / 评价） -->
<template>
  <section class="detail">
    <div v-if="!detail && loading" class="placeholder"><n-spin size="small" /></div>
    <div v-else-if="!detail" class="placeholder">
      <n-icon :size="34" class="ph-icon"><MedkitOutline /></n-icon>
      <p>从左侧选择一份病历开始审阅</p>
    </div>

    <template v-else>
      <header class="d-head">
        <div class="d-title">
          <h2>{{ detail.record.sheepId || '未填羊号' }}</h2>
          <n-tag size="small" :bordered="false" round>{{ detail.record.agentMode || '—' }}</n-tag>
          <span class="mono d-no">{{ detail.record.diagnosisNo }}</span>
        </div>
        <n-button size="small" @click="emit('chat')">
          <template #icon><n-icon><ChatbubblesOutline /></n-icon></template>
          AI 助手
        </n-button>
      </header>

      <n-scrollbar class="d-body">
        <div class="d-inner">
          <CaseSummary
            :record="detail.record"
            :symptoms="detail.symptoms"
            :medias="detail.medias"
          />

          <TreatmentPanel
            :treatments="detail.treatments"
            @create="emit('create-treatment')"
            @edit="(t) => emit('edit-treatment', t)"
            @approve="(t) => emit('approve', t)"
            @reject="(t) => emit('reject', t)"
            @remove="(t) => emit('remove', t)"
          />

          <FeedbackPanel
            :rating="fbRating"
            :comment="fbComment"
            @update:rating="(v) => emit('update:fbRating', v)"
            @update:comment="(v) => emit('update:fbComment', v)"
            @submit="emit('submit-feedback')"
          />
        </div>
      </n-scrollbar>
    </template>
  </section>
</template>

<script setup lang="ts">
import { ChatbubblesOutline, MedkitOutline } from '@vicons/ionicons5'
import type { CaseDetail, TreatmentItem } from '@/lib/api/expert'
import CaseSummary from './CaseSummary.vue'
import TreatmentPanel from './TreatmentPanel.vue'
import FeedbackPanel from './FeedbackPanel.vue'

defineProps<{ detail: CaseDetail | null; loading: boolean; fbRating: number; fbComment: string }>()

const emit = defineEmits<{
  chat: []
  'create-treatment': []
  'edit-treatment': [TreatmentItem]
  approve: [TreatmentItem]
  reject: [TreatmentItem]
  remove: [TreatmentItem]
  'update:fbRating': [number]
  'update:fbComment': [string]
  'submit-feedback': []
}>()
</script>

<style scoped>
.detail {
  display: flex;
  flex-direction: column;
  min-height: 0;
  border-radius: var(--radius-md);
  background: var(--surface);
  border: 1px solid var(--border);
  box-shadow: var(--shadow-2);
  overflow: hidden;
}

.placeholder {
  margin: auto;
  text-align: center;
  color: var(--text-faint);
  font-size: var(--text-sm);
}

.ph-icon {
  color: var(--border-strong);
  margin-bottom: var(--space-2);
}

.d-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  padding: var(--space-4);
  border-bottom: 1px solid var(--border);
}

.d-title {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  min-width: 0;
}

.d-title h2 {
  margin: 0;
  font-size: var(--text-lg);
  font-weight: 700;
  color: var(--text);
}

.d-no {
  font-size: var(--text-xs);
  color: var(--text-faint);
}

.mono {
  font-variant-numeric: tabular-nums;
}

.d-body {
  flex: 1;
  min-height: 0;
}

.d-inner {
  padding: var(--space-4);
  display: flex;
  flex-direction: column;
  gap: var(--space-5);
}
</style>
