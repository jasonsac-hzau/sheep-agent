<!-- 七段式结论文本 -->
<template>
  <div class="sections">
    <div v-for="s in items" :key="s.key" class="sec" :class="{ danger: s.danger }">
      <button type="button" class="sec-head" @click="toggle(s.key)">
        <span class="sec-idx">{{ s.index }}</span>
        <span class="sec-title">{{ s.title }}</span>
        <n-icon class="chev" :class="{ open: isOpen(s.key) }"><ChevronForwardOutline /></n-icon>
      </button>
      <div v-show="isOpen(s.key)" class="sec-body">
        <MarkdownView :text="s.content || '—'" />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ChevronForwardOutline } from '@vicons/ionicons5'
import MarkdownView from '@/components/ui/MarkdownView.vue'

const props = defineProps<{ sections: Record<string, string> }>()

/** 与后端 m10_output.answer.SECTION_KEYS 顺序一致 */
const SECTION_DEFS = [
  { key: 'redflag', title: '应急处置', danger: true },
  { key: 'conclusion', title: '阶段性结论' },
  { key: 'evidence', title: '判断依据' },
  { key: 'differential', title: '鉴别诊断' },
  { key: 'pending', title: '还需确认' },
  { key: 'treatment', title: '处置建议' },
  { key: 'risk', title: '风险提示' },
  { key: 'prognosis', title: '预后与复诊' },
]

const CN_NUM = ['一', '二', '三', '四', '五', '六', '七', '八']

const items = computed(() =>
  SECTION_DEFS.map((d, i) => ({
    ...d,
    index: CN_NUM[i],
    content: props.sections[d.key] || '',
  })).filter((s) => s.content), // 空段不占位
)

// 默认只展开前两段，避免一屏塞满
const openKeys = ref<Set<string>>(new Set())

watch(
  items,
  (list) => {
    if (!list.length) return
    // 红旗永远展开；其余默认展开前两段
    const forced = list.filter((s) => s.danger).map((s) => s.key)
    const rest = list.filter((s) => !s.danger).slice(0, 2).map((s) => s.key)
    openKeys.value = new Set([...forced, ...rest])
  },
  { immediate: true },
)

const isOpen = (k: string) => openKeys.value.has(k)

function toggle(k: string) {
  const next = new Set(openKeys.value)
  if (next.has(k)) next.delete(k)
  else next.add(k)
  openKeys.value = next
}
</script>

<style scoped>
.sections {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.sec {
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  overflow: hidden;
  background: var(--surface);
}

.sec.danger {
  border-color: var(--danger-300, #fca5a5);
  background: var(--danger-50, #fef2f2);
}

.sec.danger .sec-head {
  background: var(--danger-50, #fef2f2);
}

.sec.danger .sec-idx {
  background: var(--danger-100, #fee2e2);
  color: var(--danger-700, #b91c1c);
}

.sec.danger .sec-title {
  color: var(--danger-700, #b91c1c);
}

.sec-head {
  width: 100%;
  display: flex;
  align-items: center;
  gap: var(--space-2);
  padding: var(--space-3);
  border: none;
  background: var(--surface-raised);
  cursor: pointer;
  text-align: left;
  transition: background var(--dur) var(--ease);
}

.sec-head:hover {
  background: var(--surface-hover);
}

.sec-idx {
  width: 18px;
  height: 18px;
  border-radius: var(--radius-sm);
  display: grid;
  place-items: center;
  background: var(--brand-100);
  color: var(--brand-700);
  font-size: var(--text-xs);
  font-weight: 700;
  flex: 0 0 18px;
}

.sec-title {
  flex: 1;
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--text);
}

.chev {
  color: var(--text-faint);
  transition: transform var(--dur) var(--ease);
}

.chev.open {
  transform: rotate(90deg);
}

.sec-body {
  padding: var(--space-3);
  border-top: 1px solid var(--border);
}
</style>
