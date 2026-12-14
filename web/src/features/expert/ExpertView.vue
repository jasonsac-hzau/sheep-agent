<!-- 专家工作台：编排层（列表 / 详情 / 处置 / 助手），业务在 composable 与子组件 -->
<template>
  <div class="expert">
    <CaseSidebar
      v-model:keyword="keyword"
      v-model:feedback-filter="feedbackFilter"
      :cases="cases"
      :loading="loading"
      :current-id="currentId"
      @search="loadList"
      @select="onSelect"
    />

    <CaseDetail
      :detail="detail"
      :loading="detailLoading"
      :fb-rating="fbRating"
      :fb-comment="fbComment"
      @chat="chatOpen = true"
      @create-treatment="openEditor()"
      @edit-treatment="openEditor"
      @approve="approve"
      @reject="reject"
      @remove="remove"
      @update:fb-rating="fbRating = $event"
      @update:fb-comment="fbComment = $event"
      @submit-feedback="submitFeedback"
    />

    <TreatmentEditor
      v-model:show="editorOpen"
      :treatment="editing"
      :prescriptions="prescriptions"
      :saving="saving"
      @save="save"
    />

    <ExpertChatDrawer
      :key="currentId ?? 'empty'"
      v-model:show="chatOpen"
      :record-id="detail?.record.id"
    />
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import CaseSidebar from './components/CaseSidebar.vue'
import CaseDetail from './components/CaseDetail.vue'
import TreatmentEditor from './components/TreatmentEditor.vue'
import ExpertChatDrawer from './components/ExpertChatDrawer.vue'
import { useCaseList } from './composables/useCaseList'
import { useCaseDetail } from './composables/useCaseDetail'
import { useTreatment } from './composables/useTreatment'

const { keyword, feedbackFilter, cases, loading, currentId, load: loadList, select } = useCaseList()

const {
  detail, loading: detailLoading, fbRating, fbComment,
  load: loadDetail, reload, submitFeedback,
} = useCaseDetail(() => loadList())

const {
  prescriptions, editorOpen, saving, editing,
  openEditor, save, approve, reject, remove,
} = useTreatment(detail, async () => {
  await Promise.all([reload(), loadList()])
})

const chatOpen = ref(false)

async function onSelect(id: number) {
  select(id)
  await loadDetail(id)
}

onMounted(loadList)
</script>

<style scoped>
.expert {
  display: grid;
  grid-template-columns: 320px minmax(0, 1fr);
  gap: var(--space-4);
  height: calc(100vh - 56px - var(--space-6) * 2);
  min-height: 520px;
}

@media (max-width: 1024px) {
  .expert {
    grid-template-columns: 1fr;
    grid-template-rows: auto minmax(0, 1fr);
  }
}
</style>
