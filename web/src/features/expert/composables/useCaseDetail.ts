/** 病历详情与诊断评价。 */
import { ref } from 'vue'
import { useMessage } from 'naive-ui'
import { expertApi, type CaseDetail } from '@/lib/api/expert'
import { useLatestRequest } from './useLatestRequest'

export function useCaseDetail(onFeedbackSaved: () => void) {
  const message = useMessage()
  const detail = ref<CaseDetail | null>(null)
  const fbRating = ref(0)
  const fbComment = ref('')
  const { loading, run } = useLatestRequest()

  function resetFeedback() {
    fbRating.value = 0
    fbComment.value = ''
  }

  function showError(error: unknown) {
    message.error(error instanceof Error ? error.message : '加载病历失败')
  }

  function load(id: number) {
    detail.value = null
    resetFeedback()
    return run(
      (signal) =>
        Promise.all([
          expertApi.detail(id, signal),
          expertApi.feedback(id, signal).catch(() => undefined),
        ]),
      ([record, feedback]) => {
        detail.value = record
        if (feedback === undefined) message.warning('评价加载失败，请重新选择病历后重试')
        fbRating.value = feedback?.rating ?? 0
        fbComment.value = feedback?.comment ?? ''
      },
      showError,
    )
  }

  /** 处置增删审不应清空正在编辑的评价。 */
  async function reload() {
    const id = detail.value?.record.id
    if (!id) return
    await run(
      (signal) => expertApi.detail(id, signal),
      (record) => {
        detail.value = record
      },
      showError,
    )
  }

  async function submitFeedback() {
    if (!detail.value || !fbRating.value) return
    try {
      await expertApi.submitFeedback({
        record_id: detail.value.record.id,
        rating: fbRating.value,
        comment: fbComment.value,
      })
      message.success('评价已提交')
      onFeedbackSaved()
    } catch (e: any) {
      message.error(e?.message || '提交失败')
    }
  }

  return { detail, loading, fbRating, fbComment, load, reload, submitFeedback, resetFeedback }
}
