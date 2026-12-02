/**
 * 问诊会话状态机（按后端方案重做）。
 *
 * 与旧实现的差别：
 *  1. 会话惰性创建——用户先说话，第一条消息发出时才 POST /v1/consultations；
 *  2. 结构化信息变为"可选补充"，不再强制 5 项必填；
 *  3. 红旗单独暴露成 redflag，由页面置顶展示；
 *  4. 候选级（stage>=1）即可归档，低把握病例不再丢失。
 */

import { computed, reactive, ref, shallowRef } from 'vue'
import {
  consultApi,
  recordApi,
  type ConsultationCreated,
  type Impression,
} from '@/lib/api/consultation'
import { predictStream, type ThinkingStep } from '@/lib/sse'
import { getDisplayName } from '@/lib/api/client'

export interface ChatMessage {
  role: 'user' | 'ai'
  text: string
  streaming?: boolean
  time?: string
  /** 本轮工具轨迹，渲染在气泡内 */
  steps?: ThinkingStep[]
  /** 模型推理原文（流式追加） */
  reasoning?: string
  /** 是否仍在跑 */
  live?: boolean
  /** 轨迹是否收起 */
  collapsed?: boolean
}

export type RunMode = 'A' | 'B' | 'C'

export const MODE_TEXT: Record<string, string> = {
  A: 'A 快速',
  C: 'C 标准',
  B: 'B 疑难',
}

export interface SetupSlots {
  run_mode: RunMode
  sheep_id: string
  reporter_name: string
  age_days: number | null
  sex: string | null
  temperature_c: number | null
  appetite: string | null
  spirit: string | null
  course_hours: number | null
  region: string
  season: string | null
  onset_count: number | null
  feces_type: string | null
  rumen_motility: string | null
  gestation_stage: string | null
}

export function emptySetup(): SetupSlots {
  return {
    run_mode: 'C',
    sheep_id: '',
    reporter_name: getDisplayName() || '',
    age_days: null,
    sex: null,
    temperature_c: null,
    appetite: null,
    spirit: null,
    course_hours: null,
    region: '',
    season: null,
    onset_count: null,
    feces_type: null,
    rumen_motility: null,
    gestation_stage: null,
  }
}

function nowTime(): string {
  const d = new Date()
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

export function useConsultation() {
  const sessionId = ref<number | null>(null)
  const sessionNo = ref('')
  const sheepId = ref('')
  const reporter = ref('')
  const mode = ref<RunMode>('C')
  const setup = reactive<SetupSlots>(emptySetup())

  const messages = ref<ChatMessage[]>([])
  /** 步骤变化时自增，供聊天区触发滚动 */
  const scrollTick = ref(0)
  const impression = ref<Impression | null>(null)
  const sections = ref<Record<string, string>>({})
  const modelNotice = ref('')
  const sending = ref(false)

  const hasSession = computed(() => sessionId.value !== null)
  /** 输入框常开：没有会话时首条消息会自动建档 */
  const active = computed(() => true)
  const stage = computed<number | null>(() => impression.value?.stage ?? null)
  const topList = computed(() => impression.value?.top ?? [])
  const redflag = computed(() => impression.value?.redflag ?? null)
  /** 候选级即可归档；低把握需在病历里标注 */
  const canSave = computed(() => hasSession.value && (stage.value ?? 0) >= 1)
  const lowConfidence = computed(() => topList.value[0]?.grade === 'low')

  const SESSION_KEY = 'diag_session_id'

  function persistSession() {
    try {
      if (sessionId.value) sessionStorage.setItem(SESSION_KEY, String(sessionId.value))
      else sessionStorage.removeItem(SESSION_KEY)
    } catch {
      /* 隐私模式忽略 */
    }
  }

  let abortCurrent: (() => void) | null = null

  // 推理增量按帧合并，避免一字符一次渲染
  let reasonBuf = ''
  let reasonRaf = 0
  let currentAi = -1

  function flushReasoning() {
    if (!reasonBuf) return
    const m = messages.value[currentAi]
    if (m) m.reasoning = (m.reasoning || '') + reasonBuf
    reasonBuf = ''
  }

  function queueReasoning(text: string) {
    reasonBuf += text
    if (reasonRaf || typeof requestAnimationFrame === 'undefined') {
      if (typeof requestAnimationFrame === 'undefined') flushReasoning()
      return
    }
    reasonRaf = requestAnimationFrame(() => {
      reasonRaf = 0
      flushReasoning()
    })
  }

  function resetStreamState() {
    if (reasonRaf) cancelAnimationFrame(reasonRaf)
    reasonRaf = 0
    reasonBuf = ''
    modelNotice.value = ''
  }

  function pushAi(text = ''): number {
    messages.value.push({
      role: 'ai', text, streaming: true, time: nowTime(),
      steps: [], reasoning: '', live: true, collapsed: false,
    })
    currentAi = messages.value.length - 1
    return currentAi
  }

  /** 气泡内的步骤数组（当前这轮） */
  function stepsOf(idx: number): ThinkingStep[] {
    const m = messages.value[idx]
    if (!m) return []
    if (!m.steps) m.steps = []
    return m.steps
  }

  function applyCreated(data: ConsultationCreated) {
    sessionId.value = data.id
    sessionNo.value = data.session_no
    mode.value = (data.run_mode as RunMode) || 'C'
    sheepId.value = String(data.slots?.sheep_id || data.sheep_id || '')
    reporter.value = setup.reporter_name || getDisplayName()
    persistSession()
  }

  /** 刷新后从后端恢复会话与对话历史；无记录或已删除返回 false */
  async function restore(): Promise<boolean> {
    let id = 0
    try {
      id = Number(sessionStorage.getItem(SESSION_KEY) || 0)
    } catch {
      return false
    }
    if (!id) return false
    try {
      const data = await consultApi.detail(id)
      const s = data.session
      sessionId.value = s.id
      sessionNo.value = s.session_no
      mode.value = (s.run_mode as RunMode) || 'C'
      sheepId.value = s.sheep_id || ''
      reporter.value = s.created_by_name || ''
      setup.sheep_id = sheepId.value
      setup.reporter_name = reporter.value
      setup.run_mode = mode.value
      messages.value = (data.turns || []).flatMap((t) => {
        const time = (t.created_at || '').slice(11, 16)
        return [
          { role: 'user' as const, text: t.user_text, time },
          {
            role: 'ai' as const, text: t.ai_text, time,
            steps: (t.trace || []).map((s) => ({ ...(s as ThinkingStep), status: 'ok' as const })),
            reasoning: '', live: false, collapsed: true,
          },
        ]
      })
      const last = (data.turns || [])[(data.turns || []).length - 1]
      impression.value = (last?.impression as Impression) ?? null
      sections.value = last?.sections ?? {}

      return true
    } catch {
      try {
        sessionStorage.removeItem(SESSION_KEY)
      } catch {
        /* ignore */
      }
      return false
    }
  }

  async function ensureSession(): Promise<number | null> {
    if (sessionId.value) return sessionId.value
    const slots: Record<string, unknown> = {}
    for (const [k, v] of Object.entries(setup)) {
      if (k === 'run_mode' || k === 'reporter_name') continue
      if (v !== null && v !== '') slots[k] = v
    }
    const data = await consultApi.create({
      sheep_id: setup.sheep_id || '未编号',
      reporter_name: setup.reporter_name || getDisplayName(),
      run_mode: setup.run_mode,
      slots,
    })
    applyCreated(data)
    return data.id
  }

  function runStream(text: string) {
    if (!sessionId.value) return
    const idx = pushAi()
    sending.value = true
    resetStreamState()

    abortCurrent = predictStream(sessionId.value, text, {
      onThinkingStart: resetStreamState,
      onThinking: () => {},
      onThinkingDelta: (t) => {
        queueReasoning(t)
      },
      onStepStart: (p) => {
        stepsOf(idx).push({
          step: p.step,
          action: p.action,
          reason: p.reason,
          source: p.source,
          summary: '',
          ts_ms: p.ts_ms || 0,
          status: 'running',
        })
        scrollTick.value++
      },
      onToolCall: (p) => {
        const last = [...stepsOf(idx)].reverse().find((s) => s.action === p.tool)
        if (last) {
          last.tool = p.tool
          last.args = p.args || ''
          last.summary = '调用中…'
          last.status = 'running'
        }
      },
      onToolResult: (p) => {
        const last = [...stepsOf(idx)].reverse().find((s) => s.action === p.tool)
        if (last) {
          last.summary = p.summary
          last.status = p.ok === false ? 'error' : 'ok'
        }
      },
      onStepThinking: (p) => {
        const target = stepsOf(idx).find((s) => s.step === p.step)
        if (target) target.reasoning = p.text || ''
      },
      onStepEnd: (p) => {
        const target = stepsOf(idx).find((s) => s.step === p.step)
        if (target) {
          target.duration_ms = p.duration_ms
          target.status = 'ok'
        }
      },
      onAnswerDelta: (t) => {
        const m = messages.value[idx]
        if (m) m.text += t
      },
      onNotice: (t) => {
        modelNotice.value = typeof t === 'string' ? t : ''
      },
      onDone: (payload) => {
        flushReasoning()
        sending.value = false
        const m = messages.value[idx]
        if (m) {
          m.text = payload.answer || m.text
          m.streaming = false
          m.live = false
          m.collapsed = true
        }
        impression.value = payload.impression ?? null
        sections.value = payload.sections ?? {}
        if (payload.model_status === 'rule') {
          modelNotice.value = '未配置大模型，本次为规则引擎输出'
        } else if (payload.model_status === 'degraded') {
          modelNotice.value = payload.model_hint
            ? `模型未生效（${payload.model_hint}），本次为规则引擎输出`
            : '模型未生效，本次为规则引擎输出'
        }
      },
      onError: (e) => {
        sending.value = false
        const m = messages.value[idx]
        if (m) {
          m.streaming = false
          m.live = false
          m.collapsed = true
          m.text = m.text || '推理失败，请重试或换个说法描述。'
        }
        modelNotice.value = '无法连接后端，请确认服务已启动'
        console.error('[predict]', e)
      },
    })
  }

  function emptyState() {
    messages.value = []
    impression.value = null
    sections.value = {}
    resetStreamState()
  }

  /** 发消息：没有会话时先建档 */
  async function send(text: string) {
    const t = text.trim()
    if (!t || sending.value) return
    messages.value.push({ role: 'user', text: t, time: nowTime() })
    try {
      await ensureSession()
      runStream(t)
    } catch (e: any) {
      sending.value = false
      modelNotice.value = e?.message || '建档失败'
    }
  }

  function reset() {
    if (sessionId.value) writeKey(sessionId.value, '')
    abortCurrent?.()
    abortCurrent = null
    sessionId.value = null
    sessionNo.value = ''
    sheepId.value = ''
    reporter.value = ''
    sending.value = false
    Object.assign(setup, emptySetup())
    persistSession()
    emptyState()
  }

  async function rebuild() {
    if (sessionId.value) {
      try {
        await consultApi.end(sessionId.value, 'rebuild')
      } catch {
        /* 结束失败不阻塞重建 */
      }
    }
    reset()
  }

  const KEY_PREFIX = 'save_idem_'

  function newIdemKey(): string {
    const c = globalThis.crypto as Crypto | undefined
    return c?.randomUUID ? c.randomUUID() : `${Date.now()}-${Math.random().toString(16).slice(2)}`
  }

  function readKey(sid: number): string {
    try {
      return sessionStorage.getItem(KEY_PREFIX + sid) || ''
    } catch {
      return ''
    }
  }

  function writeKey(sid: number, key: string): void {
    try {
      if (key) sessionStorage.setItem(KEY_PREFIX + sid, key)
      else sessionStorage.removeItem(KEY_PREFIX + sid)
    } catch {
      /* 隐私模式不可用，退化为仅内存去重 */
    }
  }

  /** 保存病历：候选级即可；同一保存动作复用幂等键，防止重复落库 */
  async function saveRecord() {
    if (!sessionId.value || !canSave.value) return { ok: false }
    const sid = sessionId.value
    // 同步取号：双击时两次调用会拿到同一个 key
    let key = readKey(sid)
    if (!key) {
      key = newIdemKey()
      writeKey(sid, key)
    }
    const form = new FormData()
    form.append('diagnosisId', `DX${Date.now()}`)
    form.append('sheepId', sheepId.value || setup.sheep_id || '未编号')
    form.append('reporter', reporter.value)
    form.append(
      'userSymptoms',
      messages.value
        .filter((m) => m.role === 'user')
        .map((m) => m.text)
        .join('；'),
    )
    form.append('aiSummaryDiagnosis', topList.value[0]?.disease_name || '')
    form.append('aiSummaryTreatment', sections.value.treatment || '')
    // 七段里没有"预防"段：把风险提示与人员防护合并进预防摘要，并标注来源，避免被误读
    form.append(
      'aiSummaryPrevention',
      sections.value.risk ? `风险与预防：\n${sections.value.risk}` : '',
    )
    form.append('symptoms', JSON.stringify(impression.value?.confirmed_evidence || []))
    form.append('sessionId', String(sid))
    form.append('agentMode', mode.value)
    form.append('confidence', topList.value[0]?.grade || '')
    try {
      const res = await recordApi.save(form, key)
      writeKey(sid, '')
      return res
    } catch (e: any) {
      // 409 = 同一 key 已用于不同内容；清掉，下一次点击用新 key 重新保存
      if (e?.status === 409) writeKey(sid, '')
      throw e
    }
  }

  emptyState()

  return {
    sessionId,
    sessionNo,
    sheepId,
    reporter,
    mode,
    modeText: computed(() => MODE_TEXT[mode.value] || mode.value),
    setup,
    messages,
    scrollTick,
    impression,
    sections,
    modelNotice,
    sending,
    active,
    hasSession,
    stage,
    topList,
    redflag,
    canSave,
    lowConfidence,
    send,
    reset,
    rebuild,
    restore,
    saveRecord,
  }
}
