/** 列表和详情各自只接受最后一次请求；离开页面时取消尚未完成的读取。 */
import { onScopeDispose, ref } from 'vue'

export function useLatestRequest() {
  const loading = ref(false)
  let current: AbortController | undefined
  onScopeDispose(() => current?.abort())

  async function run<T>(
    read: (signal: AbortSignal) => Promise<T>,
    apply: (result: T) => void,
    fail: (error: unknown) => void,
  ) {
    current?.abort()
    current = new AbortController()
    const { signal } = current
    loading.value = true
    try {
      const result = await read(signal)
      // 即使响应已抵达、取消未生效，也不能让旧数据覆盖新选择。
      if (!signal.aborted) apply(result)
    } catch (error) {
      if (!signal.aborted) fail(error)
    } finally {
      if (!signal.aborted) {
        current = undefined
        loading.value = false
      }
    }
  }

  return { loading, run }
}
