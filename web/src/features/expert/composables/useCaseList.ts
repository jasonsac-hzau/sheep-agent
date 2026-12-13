/** 左栏列表：检索、已评/未评过滤、选中态。 */
import { ref } from 'vue'
import { useMessage } from 'naive-ui'
import { expertApi, type CaseSummary } from '@/lib/api/expert'
import { useLatestRequest } from './useLatestRequest'

export function useCaseList() {
  const message = useMessage()
  const keyword = ref('')
  const feedbackFilter = ref<string | null>(null)
  const cases = ref<CaseSummary[]>([])
  const { loading, run } = useLatestRequest()
  const currentId = ref<number | null>(null)

  function load() {
    const filter = feedbackFilter.value
    const params = {
      keyword: keyword.value.trim(),
      limit: 50,
      feedback: filter === 'rated' || filter === 'unrated' ? filter : undefined,
    } as const
    return run(
      (signal) => expertApi.search(params, signal),
      (rows) => {
        cases.value = rows
      },
      (error) => {
        message.error(error instanceof Error ? error.message : '检索失败')
        cases.value = []
      },
    )
  }

  function select(id: number) {
    currentId.value = id
  }

  return { keyword, feedbackFilter, cases, loading, currentId, load, select }
}
