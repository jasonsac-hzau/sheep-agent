<!-- 专家 AI 助手抽屉：按当前病历提问 -->
<template>
  <n-drawer
    :show="show"
    :width="440"
    placement="right"
    @update:show="(v: boolean) => emit('update:show', v)"
  >
    <n-drawer-content title="专家 AI 助手" closable>
      <div class="chat">
        <div ref="listRef" class="chat-list">
          <div v-for="(m, i) in messages" :key="i" :class="['chat-msg', m.role]">
            <span class="chat-who">{{ m.role === 'user' ? '我' : 'AI' }}</span>
            <div class="chat-bubble">
              <MarkdownView v-if="m.role === 'assistant'" :text="m.content" />
              <template v-else>{{ m.content }}</template>
            </div>
          </div>
          <n-spin v-if="sending" size="small" class="chat-loading" />
        </div>
        <div class="chat-input">
          <n-input
            v-model:value="draft"
            type="textarea"
            :rows="2"
            placeholder="就这份病历提问，例如：这个方案的风险点是什么？"
            @keydown.enter.exact.prevent="onSend"
          />
          <n-button type="primary" :loading="sending" :disabled="!draft.trim()" @click="onSend">
            发送
          </n-button>
        </div>
      </div>
    </n-drawer-content>
  </n-drawer>
</template>

<script setup lang="ts">
import { nextTick, ref, watch } from 'vue'
import MarkdownView from '@/components/ui/MarkdownView.vue'
import { useExpertChat } from '../composables/useExpertChat'

const props = defineProps<{ show: boolean; recordId?: number }>()
const emit = defineEmits<{ 'update:show': [boolean] }>()

const { messages, draft, sending, send, reset } = useExpertChat()
const listRef = ref<HTMLElement | null>(null)

/** 切换病历时清空对话，与重构前一致 */
watch(
  () => props.recordId,
  () => reset(),
)

watch(
  () => [messages.value.length, sending.value],
  async () => {
    await nextTick()
    if (listRef.value) listRef.value.scrollTop = listRef.value.scrollHeight
  },
)

function onSend() {
  if (!props.recordId) return
  send(props.recordId)
}
</script>

<style scoped>
.chat {
  display: flex;
  flex-direction: column;
  height: 100%;
  gap: var(--space-3);
}

.chat-list {
  flex: 1;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  padding-bottom: var(--space-2);
}

.chat-msg {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.chat-who {
  font-size: var(--text-xs);
  color: var(--text-faint);
}

.chat-bubble {
  padding: var(--space-3);
  border-radius: var(--radius-sm);
  font-size: var(--text-sm);
  line-height: 1.8;
}

.chat-msg.user .chat-bubble {
  background: var(--brand-50);
  white-space: pre-wrap;
}

.chat-msg.assistant .chat-bubble {
  background: var(--surface-raised);
  border: 1px solid var(--border);
}

.chat-loading {
  align-self: center;
}

.chat-input {
  display: flex;
  gap: var(--space-2);
  align-items: flex-end;
}
</style>
