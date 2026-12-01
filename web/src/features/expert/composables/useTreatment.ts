/** 处置记录：处方库缓存、编辑器状态、增改审删。 */
import { reactive, ref, type Ref } from 'vue'
import { useDialog, useMessage } from 'naive-ui'
import { expertApi, type CaseDetail, type TreatmentItem } from '@/lib/api/expert'
import { prescriptionApi, type Prescription } from '@/lib/api/prescription'

export interface TreatmentForm {
  prescriptionId: number | null
  planContent: string
  nextTreatmentDate: string | null
}

export function useTreatment(detail: Ref<CaseDetail | null>, reload: () => Promise<void>) {
  const message = useMessage()
  const dialog = useDialog()

  const prescriptions = ref<Prescription[]>([])
  const editorOpen = ref(false)
  const saving = ref(false)
  const editing = ref<TreatmentItem | null>(null)
  const form = reactive<TreatmentForm>({
    prescriptionId: null,
    planContent: '',
    nextTreatmentDate: null,
  })

  async function loadPrescriptions() {
    if (prescriptions.value.length) return
    try {
      prescriptions.value = await prescriptionApi.list()
    } catch {
      /* 处方库为空或接口失败不阻塞 */
    }
  }

  function openEditor(t?: TreatmentItem) {
    loadPrescriptions()
    editing.value = t ?? null
    form.prescriptionId = t?.prescriptionId ?? null
    form.planContent = t?.planContent ?? ''
    form.nextTreatmentDate = t?.nextTreatmentDate ?? null
    editorOpen.value = true
  }

  async function save(payload: TreatmentForm) {
    if (!detail.value) return
    if (!payload.planContent.trim()) {
      message.warning('请填写治疗方案内容')
      return
    }
    saving.value = true
    try {
      if (editing.value) {
        await expertApi.updateTreatment({
          treatmentId: editing.value.id,
          plan_content: payload.planContent,
          prescription_id: payload.prescriptionId,
          next_treatment_date: payload.nextTreatmentDate,
        })
        message.success('治疗记录已更新')
      } else {
        await expertApi.createTreatment({
          recordId: detail.value.record.id,
          planContent: payload.planContent,
          prescriptionId: payload.prescriptionId,
        })
        message.success('治疗记录已创建（待审核）')
      }
      editorOpen.value = false
      await reload()
    } catch (e: any) {
      message.error(e?.message || '保存失败')
    } finally {
      saving.value = false
    }
  }

  async function audit(t: TreatmentItem, approved: boolean) {
    try {
      await (approved ? expertApi.approveTreatment(t.id) : expertApi.rejectTreatment(t.id))
      message.success(approved ? '已通过' : '已驳回')
      await reload()
    } catch (e: any) {
      message.error(e?.message || '操作失败')
    }
  }

  function remove(t: TreatmentItem) {
    dialog.warning({
      title: '删除治疗记录',
      content: '删除后不可恢复，确定继续吗？',
      positiveText: '删除',
      negativeText: '取消',
      onPositiveClick: async () => {
        try {
          await expertApi.deleteTreatment(t.id)
          message.success('已删除')
          await reload()
        } catch (e: any) {
          message.error(e?.message || '删除失败')
        }
      },
    })
  }

  return {
    prescriptions, editorOpen, saving, editing, form,
    openEditor, save, approve: (t: TreatmentItem) => audit(t, true),
    reject: (t: TreatmentItem) => audit(t, false), remove,
  }
}
