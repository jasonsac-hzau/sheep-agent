/** 通过实际 API 客户端和 Vue composable 模拟乱序 HTTP 响应；不监听端口、不联网。 */
import assert from 'node:assert/strict'
import { after, before, test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { effectScope } from 'vue'

let server, useCaseDetail, useCaseList, expertApi
const storage = Object.getOwnPropertyDescriptor(globalThis, 'localStorage')

before(async () => {
  Object.defineProperty(globalThis, 'localStorage', {
    configurable: true,
    value: { getItem: () => null },
  })
  server = await createServer({
    configFile: false,
    envFile: false,
    optimizeDeps: { noDiscovery: true, include: [] },
    ssr: { noExternal: ['naive-ui'] },
    server: { middlewareMode: true, hmr: false, watch: null },
    resolve: { alias: { '@': fileURLToPath(new URL('../src', import.meta.url)) } },
    plugins: [
      {
        name: 'test-notifications',
        enforce: 'pre',
        resolveId: (id) => (id === 'naive-ui' ? '\0messages' : null),
        load: (id) =>
          id === '\0messages'
            ? 'export const useMessage = () => ({error() {}, warning() {}, success() {}})'
            : null,
      },
    ],
  })
  const base = '/src/features/expert/composables'
  ;({ useCaseDetail } = await server.ssrLoadModule(`${base}/useCaseDetail.ts`))
  ;({ useCaseList } = await server.ssrLoadModule(`${base}/useCaseList.ts`))
  ;({ expertApi } = await server.ssrLoadModule('/src/lib/api/expert.ts'))
})

after(async () => {
  if (storage) Object.defineProperty(globalThis, 'localStorage', storage)
  else delete globalThis.localStorage
  await server?.close()
})

function harness(t) {
  const requests = []
  t.mock.method(
    globalThis,
    'fetch',
    (url, init) =>
      new Promise((resolve, reject) => {
        requests.push({
          url,
          init,
          reject,
          finish: (data) => resolve(Response.json(data)),
        })
      }),
  )
  const scope = effectScope()
  t.after(() => scope.stop())
  return { requests, scope }
}

test('筛选快速切换：旧请求的失败不清空新结果，也不提前结束加载', async (t) => {
  const { requests, scope } = harness(t)
  const list = scope.run(useCaseList)
  const first = list.load()
  list.feedbackFilter.value = 'rated'
  const second = list.load()
  assert.match(requests[1].url, /feedback=rated/)
  assert.equal(requests[0].init.signal.aborted, true)
  requests[0].reject(new Error('stale'))
  await first
  assert.equal(list.loading.value, true)
  requests[1].finish([{ id: 2 }])
  await second
  assert.equal(list.cases.value[0].id, 2)
  assert.equal(list.loading.value, false)
})

test('病历和评价均按最后选中项更新；刷新处置保留评价草稿', async (t) => {
  const { requests, scope } = harness(t)
  const state = scope.run(() => useCaseDetail(() => {}))
  const first = state.load(1)
  const second = state.load(2)
  assert.equal(requests[0].init.signal.aborted, true)
  assert.equal(requests[1].init.signal.aborted, true)
  requests[2].finish({ record: { id: 2 } })
  requests[3].finish({ rating: 4, comment: 'second' })
  await second
  requests[0].finish({ record: { id: 1 } })
  requests[1].finish({ rating: 1, comment: 'first' })
  await first
  assert.equal(state.detail.value.record.id, 2)
  assert.equal(state.fbRating.value, 4)
  assert.equal(state.fbComment.value, 'second')
  state.fbComment.value = 'draft'
  const reload = state.reload()
  requests[4].finish({ record: { id: 2 } })
  await reload
  assert.equal(state.fbComment.value, 'draft')
})

test('离开页面后迟到的回复不会重新写入状态', async (t) => {
  const { requests, scope } = harness(t)
  const list = scope.run(useCaseList)
  const pending = list.load()
  scope.stop()
  assert.equal(requests[0].init.signal.aborted, true)
  requests[0].finish([{ id: 1 }])
  await pending
  assert.equal(list.cases.value.length, 0)
})

test('编辑处置使用后端的 id 字段并保留显式清空', async (t) => {
  const { requests } = harness(t)
  const pending = expertApi.updateTreatment({ treatmentId: 9, prescription_id: null })
  const { url, init } = requests[0]
  assert.equal(url, '/v1/expert/treatment/update')
  assert.equal(init.method, 'PUT')
  assert.deepEqual(JSON.parse(init.body), { id: 9, prescription_id: null })
  requests[0].finish({ ok: true })
  await pending
})
