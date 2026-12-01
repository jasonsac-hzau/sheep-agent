<!-- 病历概要：AI 结论 + 症状 + 影像 -->
<template>
  <div class="wrap">
    <div class="block">
      <div class="block-label">AI 诊断</div>
      <div class="diag-card">
        <p class="diag-main">{{ record.aiSummaryDiagnosis || '—' }}</p>
        <div v-if="record.userSymptomsText" class="diag-sym">
          <span class="lbl">报诊描述</span>{{ record.userSymptomsText }}
        </div>
        <div v-if="record.aiSummaryTreatment" class="diag-sec">
          <span class="lbl">处置建议</span>
          <p>{{ record.aiSummaryTreatment }}</p>
        </div>
        <div v-if="record.aiSummaryPrevention" class="diag-sec">
          <span class="lbl">预防 / 风险</span>
          <p>{{ record.aiSummaryPrevention }}</p>
        </div>
      </div>
    </div>

    <div v-if="symptoms.length" class="block">
      <div class="block-label">症状（{{ symptoms.length }}）</div>
      <div class="chips">
        <n-tag v-for="s in symptoms" :key="s.id" size="small" :bordered="false" type="info">
          {{ s.name }}
        </n-tag>
      </div>
    </div>

    <div v-if="medias.length" class="block">
      <div class="block-label">影像（{{ medias.length }}）</div>
      <div class="medias">
        <a
          v-for="m in medias"
          :key="m.id"
          :href="m.filePath"
          target="_blank"
          rel="noopener"
          class="media"
        >
          <img :src="m.filePath" :alt="m.originalName || '影像'" loading="lazy" />
        </a>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import type { CaseDetail } from '@/lib/api/expert'

defineProps<{
  record: CaseDetail['record']
  symptoms: CaseDetail['symptoms']
  medias: CaseDetail['medias']
}>()
</script>

<style scoped>
.wrap {
  display: flex;
  flex-direction: column;
  gap: var(--space-5);
}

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

.diag-card {
  padding: var(--space-4);
  border-radius: var(--radius-sm);
  background: var(--grad-brand-soft);
  border: 1px solid var(--brand-100);
}

.diag-main {
  margin: 0 0 var(--space-3);
  font-size: var(--text-md);
  font-weight: 650;
  color: var(--brand-900);
}

.diag-sym {
  font-size: var(--text-sm);
  color: var(--text-muted);
  line-height: 1.7;
  margin-bottom: var(--space-3);
}

.diag-sec {
  margin-top: var(--space-2);
}

.diag-sec p {
  margin: 4px 0 0;
  font-size: var(--text-sm);
  line-height: 1.8;
  color: var(--text-muted);
  white-space: pre-wrap;
}

.lbl {
  display: inline-block;
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--brand-700);
  margin-right: var(--space-2);
}

.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.medias {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.media {
  width: 88px;
  height: 88px;
  border-radius: var(--radius-sm);
  overflow: hidden;
  border: 1px solid var(--border);
  transition: all var(--dur) var(--ease);
}

.media:hover {
  border-color: var(--brand-400);
  box-shadow: var(--shadow-2);
}

.media img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}
</style>
