<!-- 诊断评价：评分 + 备注 -->
<template>
  <div class="block">
    <div class="block-label">诊断评价</div>
    <div class="fb-row">
      <n-rate :value="rating" @update:value="(v: number) => emit('update:rating', v)" />
      <n-input
        :value="comment"
        size="small"
        placeholder="补充意见（选填）"
        style="flex: 1"
        @update:value="(v: string) => emit('update:comment', v)"
      />
      <n-button size="small" :disabled="!rating" @click="emit('submit')">提交</n-button>
    </div>
  </div>
</template>

<script setup lang="ts">
defineProps<{ rating: number; comment: string }>()

const emit = defineEmits<{
  'update:rating': [number]
  'update:comment': [string]
  submit: []
}>()
</script>

<style scoped>
.block {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.block-label {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--text-faint);
  letter-spacing: 0.02em;
}

.fb-row {
  display: flex;
  align-items: center;
  gap: var(--space-3);
}
</style>
