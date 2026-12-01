/** 专家 AI 助手：消息、发送、状态。滚动由抽屉组件负责。 */
import { ref } from 'vue'
import { expertApi } from '@/lib/api/expert'

export interface ChatMessage {
  role: 'user' | 'assistant'
  content: string
}

export function useExpertChat() {
  const messages = ref<ChatMessage[]>([])
  const draft = ref('')
  const sending = ref(false)

  function reset() {
    messages.value = []
    draft.value = ''
    sending.value = false
  }

  async function send(recordId: number) {
    const text = draft.value.trim()
    if (!text || sending.value || !recordId) return
    draft.value = ''
    messages.value.push({ role: 'user', content: text })
    sending.value = true
    try {
      const res = await expertApi.chat({
        recordId,
        message: text,
        history: messages.value.slice(0, -1).map((m) => ({ role: m.role, content: m.content })),
      })
      messages.value.push({
        role: 'assistant',
        content: res.reply || res.answer || res.message || '（无回复）',
      })
    } catch (e: any) {
      messages.value.push({ role: 'assistant', content: `调用失败：${e?.message || '未知错误'}` })
    } finally {
      sending.value = false
    }
  }

  return { messages, draft, sending, send, reset }
}
