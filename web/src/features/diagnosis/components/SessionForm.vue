<!-- 补充信息（全部选填）：不填也能直接问诊，填了能少问一轮 -->
<template>
  <n-modal
    v-model:show="visible"
    preset="card"
    title="补充信息（选填）"
    class="session-form"
    :style="{ width: '720px', maxWidth: '94vw' }"
    :mask-closable="true"
  >
    <n-form :model="form" label-placement="top" require-mark-placement="right-hanging">
      <!-- ① 问诊深度 -->
      <section class="sec">
        <h3 class="sec-title">
          <span class="step">1</span>问诊深度
        </h3>
        <n-radio-group v-model:value="form.run_mode" class="mode-group">
          <n-radio-button v-for="m in MODES" :key="m.value" :value="m.value">{{ m.label }}</n-radio-button>
        </n-radio-group>
        <p class="mode-desc">{{ modeDesc }}</p>
      </section>

      <!-- ② 基本信息 -->
      <section class="sec">
        <h3 class="sec-title"><span class="step">2</span>基本信息</h3>
        <div class="grid">
          <n-form-item label="羊号">
            <n-input v-model:value="form.sheep_id" placeholder="不填则记为「未编号」" />
          </n-form-item>
          <n-form-item label="报诊人">
            <n-input v-model:value="form.reporter_name" placeholder="选填" />
          </n-form-item>
          <n-form-item label="日龄（天）">
            <n-input-number v-model:value="form.age_days" :min="0" :show-button="false" placeholder="如 365" class="w-full" />
          </n-form-item>
          <n-form-item label="性别">
            <n-select v-model:value="form.sex" :options="SEX_OPTIONS" placeholder="选填" clearable />
          </n-form-item>
        </div>
      </section>

      <!-- ③ 本次查体 -->
      <section class="sec">
        <h3 class="sec-title"><span class="step">3</span>已测到的指标</h3>
        <div class="grid">
          <n-form-item label="体温（℃）">
            <n-input-number
              v-model:value="form.temperature_c"
              :min="30"
              :max="45"
              :step="0.1"
              :show-button="false"
              placeholder="如 39.5"
              class="w-full"
            />
          </n-form-item>
          <n-form-item label="采食">
            <n-select v-model:value="form.appetite" :options="APPETITE_OPTIONS" placeholder="选填" clearable />
          </n-form-item>
          <n-form-item label="精神">
            <n-select v-model:value="form.spirit" :options="SPIRIT_OPTIONS" placeholder="选填" clearable />
          </n-form-item>
          <n-form-item label="病程（小时）">
            <n-input-number v-model:value="form.course_hours" :min="0" :show-button="false" placeholder="选填" class="w-full" />
          </n-form-item>
        </div>
      </section>

      <!-- ④ 更多 -->
      <n-collapse>
        <n-collapse-item title="更多信息（可跳过，问诊中会追问）" name="more">
          <div class="grid">
            <n-form-item label="地区">
              <n-input v-model:value="form.region" placeholder="如 华北 / 内蒙古" />
            </n-form-item>
            <n-form-item label="季节">
              <n-select v-model:value="form.season" :options="SEASON_OPTIONS" placeholder="默认按日期推断" clearable />
            </n-form-item>
            <n-form-item label="发病只数">
              <n-input-number v-model:value="form.onset_count" :min="0" :show-button="false" placeholder="选填" class="w-full" />
            </n-form-item>
            <n-form-item label="粪便">
              <n-select v-model:value="form.feces_type" :options="FECES_OPTIONS" placeholder="选填" clearable />
            </n-form-item>
            <n-form-item label="瘤胃蠕动">
              <n-select v-model:value="form.rumen_motility" :options="RUMEN_OPTIONS" placeholder="选填" clearable />
            </n-form-item>
            <n-form-item label="妊娠阶段">
              <n-select v-model:value="form.gestation_stage" :options="GESTATION_OPTIONS" placeholder="选填" clearable />
            </n-form-item>
          </div>
        </n-collapse-item>
      </n-collapse>
    </n-form>

    <template #footer>
      <div class="foot">
        <span class="foot-hint">全部选填；不填也能直接描述症状开始诊断</span>
        <div class="foot-actions">
          <n-button @click="visible = false">取消</n-button>
          <n-button type="primary" @click="submit">应用</n-button>
        </div>
      </div>
    </template>
  </n-modal>
</template>

<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import type { SetupSlots } from '../useConsultation'
import { emptySetup } from '../useConsultation'

const props = defineProps<{ setup: SetupSlots }>()
const emit = defineEmits<{ save: [SetupSlots] }>()

const visible = ref(false)
const form = reactive<SetupSlots>({ ...emptySetup() })

const MODES = [
  { value: 'A', label: 'A 快速', desc: '最多问 1 轮就出结论。适合症状典型、想尽快拿到方向。' },
  { value: 'C', label: 'C 标准', desc: '按复杂度自动决定问 1–3 轮：证据够就直出，不够只问最值钱的那一个问题。' },
  { value: 'B', label: 'B 疑难', desc: '最多问 5 轮，适合症状不典型、多系统受累或群体发病的病例。' },
]

const SEX_OPTIONS = [
  { label: '公羊', value: '公羊' },
  { label: '母羊', value: '母羊' },
]
const APPETITE_OPTIONS = ['正常', '下降', '废绝'].map((v) => ({ label: v, value: v }))
const SPIRIT_OPTIONS = ['正常', '沉郁', '兴奋'].map((v) => ({ label: v, value: v }))
const SEASON_OPTIONS = ['春', '夏', '秋', '冬'].map((s) => ({ label: s, value: s }))
const FECES_OPTIONS = ['正常', '腹泻', '干硬', '带血', '水样'].map((s) => ({ label: s, value: s }))
const RUMEN_OPTIONS = ['正常', '减弱', '消失'].map((s) => ({ label: s, value: s }))
const GESTATION_OPTIONS = ['未妊娠', '妊娠期', '产后'].map((s) => ({ label: s, value: s }))

const modeDesc = computed(() => MODES.find((m) => m.value === form.run_mode)?.desc || '')

function open() {
  Object.assign(form, props.setup, { run_mode: props.setup.run_mode || 'C' })
  visible.value = true
}

function submit() {
  emit('save', { ...form })
  visible.value = false
}

defineExpose({ open })
</script>

<style scoped>
.sec {
  margin-bottom: var(--space-5);
}

.sec-title {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  margin: 0 0 var(--space-3);
  font-size: var(--text-base);
  font-weight: 600;
  color: var(--text);
}

.step {
  width: 20px;
  height: 20px;
  border-radius: var(--radius-full);
  display: grid;
  place-items: center;
  background: var(--brand-600);
  color: var(--text-on-brand);
  font-size: var(--text-xs);
  font-weight: 700;
}

.mode-group {
  margin-bottom: var(--space-2);
}

.mode-desc {
  margin: 0;
  padding: var(--space-3);
  border-radius: var(--radius-sm);
  background: var(--surface-raised);
  border-left: 3px solid var(--brand-500);
  font-size: var(--text-sm);
  line-height: 1.7;
  color: var(--text-muted);
}

.grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0 var(--space-4);
}

.w-full {
  width: 100%;
}

.foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.foot-hint {
  font-size: var(--text-xs);
  color: var(--text-faint);
}

.foot-actions {
  display: flex;
  gap: var(--space-2);
}

@media (max-width: 640px) {
  .grid {
    grid-template-columns: 1fr;
  }
}
</style>
