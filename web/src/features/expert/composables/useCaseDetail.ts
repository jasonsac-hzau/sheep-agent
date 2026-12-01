/** 病历详情与诊断评价。 */
import { ref } from 'vue'
import { useMessage } from 'naive-ui'
import { expertApi, type CaseDetail } from '@/lib/api/expert'

export function useCaseDetail(onFeedbackSaved: () => void) {
  const message = useMessage()
  const detail = ref<CaseDetail | null>(null)
  const fbRating = ref(0)
  const fbComment = ref('')

  function resetFeedback() {
    fbRating.value = 0
    fbComment.value = ''
  }

  async function load(id: number) {
    try {
      detail.value = await expertApi.detail(id)
      resetFeedback()
      expertApi
        .feedback(id)
        .then((fb) => {
          if (fb) {
            fbRating.value = fb.rating || 0
            fbComment.value = fb.comment || ''
          }
        })
        .catch(() => {})
    } catch (e: any) {
      message.error(e?.message || '加载病历失败')
      detail.value = null
    }
  }

  /** 处置增删审后重新拉取当前病历 */
  async function reload() {
    if (detail.value) await load(detail.value.record.id)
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

  return { detail, fbRating, fbComment, load, reload, submitFeedback, resetFeedback }
}
