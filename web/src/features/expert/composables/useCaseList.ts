/** 左栏列表：检索、已评/未评过滤、选中态。 */
import { ref } from 'vue'
import { useMessage } from 'naive-ui'
import { expertApi, type CaseSummary } from '@/lib/api/expert'

export function useCaseList() {
  const message = useMessage()
  const keyword = ref('')
  const feedbackFilter = ref<string | null>(null)
  const cases = ref<CaseSummary[]>([])
  const loading = ref(false)
  const currentId = ref<number | null>(null)

  async function load() {
    loading.value = true
    try {
      cases.value = await expertApi.search({
        keyword: keyword.value.trim(),
        limit: 50,
        feedback: (feedbackFilter.value as 'rated' | 'unrated') || undefined,
      })
    } catch (e: any) {
      message.error(e?.message || '检索失败')
      cases.value = []
    } finally {
      loading.value = false
    }
  }

  function select(id: number) {
    currentId.value = id
  }

  return { keyword, feedbackFilter, cases, loading, currentId, load, select }
}
