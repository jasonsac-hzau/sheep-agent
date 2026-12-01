<!-- 病理检验录入：表单已就绪，后端暂未提供存储接口（如实标注，不假装保存成功） -->
<template>
  <div class="path">
    <n-alert type="warning" :bordered="false" class="notice" title="该模块尚未接入后端存储">
      表单可以填写，但后端目前没有病理检验的存储接口，<strong>提交不会保存任何数据</strong>。
      接入后此处会改为真实写入。
    </n-alert>

    <div class="card">
      <n-form ref="formRef" :model="form" :rules="rules" label-placement="top">
        <!-- 基础信息 -->
        <section class="sec">
          <h3 class="sec-title">基础信息</h3>
          <div class="grid">
            <n-form-item label="羊只编号" path="sheepId">
              <n-input v-model:value="form.sheepId" placeholder="如 SHEEP-2026-001" />
            </n-form-item>
            <n-form-item label="检查日期" path="checkDate">
              <n-date-picker v-model:formatted-value="form.checkDate" value-format="yyyy-MM-dd" type="date" class="w-full" />
            </n-form-item>
            <n-form-item label="送检兽医" path="doctorName">
              <n-input v-model:value="form.doctorName" placeholder="兽医姓名" />
            </n-form-item>
            <n-form-item label="样本类型" path="sampleType">
              <n-select v-model:value="form.sampleType" :options="SAMPLE_OPTIONS" placeholder="请选择" />
            </n-form-item>
          </div>
        </section>

        <!-- 检验指标 -->
        <section class="sec">
          <h3 class="sec-title">检验指标</h3>
          <div class="grid grid-3">
            <n-form-item label="白细胞计数 WBC">
              <n-input-number v-model:value="form.wbc" :min="0" :step="0.1" class="w-full" placeholder="×10⁹/L" />
            </n-form-item>
            <n-form-item label="红细胞计数 RBC">
              <n-input-number v-model:value="form.rbc" :min="0" :step="0.1" class="w-full" placeholder="×10¹²/L" />
            </n-form-item>
            <n-form-item label="血红蛋白 HGB">
              <n-input-number v-model:value="form.hgb" :min="0" :step="1" class="w-full" placeholder="g/L" />
            </n-form-item>
          </div>
          <div class="grid">
            <n-form-item label="病原体检测">
              <n-select v-model:value="form.pathogen" :options="PATHOGEN_OPTIONS" multiple placeholder="可多选" />
            </n-form-item>
            <n-form-item label="初步结论" path="conclusion">
              <n-select v-model:value="form.conclusion" :options="CONCLUSION_OPTIONS" placeholder="请选择" />
            </n-form-item>
          </div>
          <n-form-item label="详细备注">
            <n-input v-model:value="form.remarks" type="textarea" :rows="4" placeholder="病理观察描述、特殊说明…" />
          </n-form-item>
        </section>
      </n-form>

      <footer class="foot">
        <span class="foot-hint">必填项未完成时无法提交</span>
        <div class="foot-actions">
          <n-button @click="reset">重置</n-button>
          <n-button type="primary" :loading="submitting" @click="submit">提交报告</n-button>
        </div>
      </footer>
    </div>
  </div>
</template>

<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useMessage, type FormInst, type FormRules } from 'naive-ui'

const message = useMessage()
const formRef = ref<FormInst | null>(null)
const submitting = ref(false)

const SAMPLE_OPTIONS = [
  { label: '血液样本', value: 'blood' },
  { label: '组织切片', value: 'tissue' },
  { label: '粪便样本', value: 'feces' },
  { label: '尿液样本', value: 'urine' },
]
const PATHOGEN_OPTIONS = [
  { label: '巴氏杆菌', value: 'pasteurella' },
  { label: '支原体', value: 'mycoplasma' },
  { label: '寄生虫', value: 'parasite' },
  { label: '病毒未检出', value: 'virus_negative' },
]
const CONCLUSION_OPTIONS = [
  { label: '正常', value: 'normal' },
  { label: '细菌感染', value: 'bacterial_infection' },
  { label: '病毒感染', value: 'viral_infection' },
  { label: '寄生虫病', value: 'parasitic_disease' },
  { label: '需进一步复查', value: 'recheck' },
]

const blank = () => ({
  sheepId: '',
  checkDate: null as string | null,
  doctorName: '',
  sampleType: null as string | null,
  wbc: null as number | null,
  rbc: null as number | null,
  hgb: null as number | null,
  pathogen: [] as string[],
  conclusion: null as string | null,
  remarks: '',
})

const form = reactive(blank())

const rules: FormRules = {
  sheepId: [{ required: true, message: '请填写羊只编号', trigger: ['blur', 'input'] }],
  checkDate: [{ required: true, message: '请选择检查日期', trigger: ['blur', 'change'] }],
  doctorName: [{ required: true, message: '请填写送检兽医', trigger: ['blur', 'input'] }],
  sampleType: [{ required: true, message: '请选择样本类型', trigger: ['blur', 'change'] }],
  conclusion: [{ required: true, message: '请选择初步结论', trigger: ['blur', 'change'] }],
}

function reset() {
  Object.assign(form, blank())
}

async function submit() {
  try {
    await formRef.value?.validate()
  } catch {
    message.warning('请先补全必填项')
    return
  }
  submitting.value = true
  // 诚实处理：后端无存储接口，不做假的成功提示
  setTimeout(() => {
    submitting.value = false
    message.warning('后端尚未提供病理检验存储接口，本次填写未保存')
  }, 300)
}
</script>

<style scoped>
.path {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
  max-width: 1000px;
}

.notice {
  border-radius: var(--radius-md);
}

.card {
  padding: var(--space-6);
  border-radius: var(--radius-md);
  background: var(--surface);
  border: 1px solid var(--border);
  box-shadow: var(--shadow-2);
}

.sec {
  margin-bottom: var(--space-6);
}

.sec-title {
  margin: 0 0 var(--space-4);
  padding-bottom: var(--space-2);
  border-bottom: 1px solid var(--border);
  font-size: var(--text-base);
  font-weight: 600;
  color: var(--text);
}

.grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0 var(--space-4);
}

.grid-3 {
  grid-template-columns: repeat(3, minmax(0, 1fr));
}

.w-full {
  width: 100%;
}

.foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-top: var(--space-4);
  border-top: 1px solid var(--border);
}

.foot-hint {
  font-size: var(--text-xs);
  color: var(--text-faint);
}

.foot-actions {
  display: flex;
  gap: var(--space-2);
}

@media (max-width: 720px) {
  .grid,
  .grid-3 {
    grid-template-columns: 1fr;
  }
}
</style>
