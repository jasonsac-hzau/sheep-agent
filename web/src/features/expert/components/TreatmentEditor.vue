<!-- 治疗编辑弹窗：处方带入 + 内容 + 下次日期 -->
<template>
  <n-modal
    :show="show"
    preset="card"
    title="治疗记录"
    :style="{ width: '620px', maxWidth: '94vw' }"
    @update:show="(v: boolean) => emit('update:show', v)"
  >
    <n-form label-placement="top">
      <n-form-item label="从处方库选取（可选，选中后内容快照写入）">
        <n-select
          v-model:value="form.prescriptionId"
          :options="options"
          placeholder="搜索或直接选择处方"
          filterable
          clearable
          @update:value="onPick"
        />
      </n-form-item>
      <n-form-item label="治疗方案内容">
        <n-input
          v-model:value="form.planContent"
          type="textarea"
          :rows="8"
          placeholder="记录用药、剂量、疗程等；也可从上方处方库带入后修改"
        />
      </n-form-item>
      <n-form-item label="下次治疗日期（选填）">
        <n-date-picker
          v-model:formatted-value="form.nextTreatmentDate"
          value-format="yyyy-MM-dd"
          type="date"
          clearable
        />
      </n-form-item>
    </n-form>
    <template #footer>
      <div class="modal-foot">
        <n-button @click="emit('update:show', false)">取消</n-button>
        <n-button type="primary" :loading="saving" @click="submit">保存</n-button>
      </div>
    </template>
  </n-modal>
</template>

<script setup lang="ts">
import { computed, reactive, watch } from 'vue'
import type { TreatmentItem } from '@/lib/api/expert'
import type { Prescription } from '@/lib/api/prescription'
import type { TreatmentForm } from '../composables/useTreatment'

const props = defineProps<{
  show: boolean
  treatment: TreatmentItem | null
  prescriptions: Prescription[]
  saving: boolean
}>()

const emit = defineEmits<{
  'update:show': [boolean]
  save: [TreatmentForm]
}>()

const form = reactive<TreatmentForm>({
  prescriptionId: null,
  planContent: '',
  nextTreatmentDate: null,
})

const options = computed(() =>
  props.prescriptions.map((p) => ({ label: p.name, value: p.id })),
)

/** 每次打开按当前记录重置表单（编辑带入，新建清空） */
watch(
  () => [props.show, props.treatment] as const,
  ([show]) => {
    if (!show) return
    form.prescriptionId = props.treatment?.prescriptionId ?? null
    form.planContent = props.treatment?.planContent ?? ''
    form.nextTreatmentDate = props.treatment?.nextTreatmentDate ?? null
  },
  { immediate: true },
)

function onPick(id: number | null) {
  if (!id) return
  const p = props.prescriptions.find((x) => x.id === id)
  if (p) form.planContent = `【${p.name}】\n${p.content}`
}

function submit() {
  emit('save', { ...form })
}
</script>

<style scoped>
.modal-foot {
  display: flex;
  justify-content: flex-end;
  gap: var(--space-2);
}
</style>
