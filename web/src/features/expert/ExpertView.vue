<!-- 专家工作台：左列表 + 右详情（症状/影像/治疗/AI 助手） -->
<template>
  <div class="expert">
    <!-- 左：检索与列表 -->
    <aside class="side">
      <div class="side-head">
        <n-input v-model:value="keyword" placeholder="羊号 / 病历号" clearable size="small" @keyup.enter="loadList">
          <template #prefix><n-icon><SearchOutline /></n-icon></template>
        </n-input>
        <n-select
          v-model:value="feedbackFilter"
          :options="FEEDBACK_OPTIONS"
          size="small"
          placeholder="全部"
          clearable
          @update:value="loadList"
        />
      </div>

      <n-scrollbar class="side-list">
        <n-spin :show="listLoading">
          <button
            v-for="c in cases"
            :key="c.id"
            type="button"
            :class="['case', { active: currentId === c.id }]"
            @click="openCase(c.id)"
          >
            <div class="case-top">
              <span class="case-sheep">{{ c.sheepId || '未填羊号' }}</span>
              <n-tag v-if="c.rating" size="tiny" type="success" round :bordered="false">
                已评 {{ c.rating }}
              </n-tag>
              <n-tag v-else size="tiny" round :bordered="false">未评</n-tag>
            </div>
            <div class="case-diag">{{ c.aiSummaryDiagnosis || '未知' }}</div>
            <div class="case-foot">
              <span class="mono">{{ c.diagnosisNo }}</span>
              <!-- 后端 treatmentCount 目前查的是 symptom_items，语义是症状数 -->
              <span class="tabular">{{ c.treatmentCount ?? 0 }} 项症状</span>
            </div>
            <div class="case-time tabular">{{ c.createdAt }}</div>
          </button>
          <n-empty v-if="!listLoading && !cases.length" description="没有匹配的病历" size="small" class="empty" />
        </n-spin>
      </n-scrollbar>
    </aside>

    <!-- 右：详情 -->
    <section class="detail">
      <div v-if="!detail" class="placeholder">
        <n-icon :size="34" class="ph-icon"><MedkitOutline /></n-icon>
        <p>从左侧选择一份病历开始审阅</p>
      </div>

      <template v-else>
        <!-- 概要 -->
        <header class="d-head">
          <div class="d-title">
            <h2>{{ detail.record.sheepId || '未填羊号' }}</h2>
            <n-tag size="small" :bordered="false" round>{{ detail.record.agentMode || '—' }}</n-tag>
            <span class="mono d-no">{{ detail.record.diagnosisNo }}</span>
          </div>
          <n-button size="small" @click="chatOpen = true">
            <template #icon><n-icon><ChatbubblesOutline /></n-icon></template>
            AI 助手
          </n-button>
        </header>

        <n-scrollbar class="d-body">
          <div class="d-inner">
            <!-- AI 结论 -->
            <div class="block">
              <div class="block-label">AI 诊断</div>
              <div class="diag-card">
                <p class="diag-main">{{ detail.record.aiSummaryDiagnosis || '—' }}</p>
                <div v-if="detail.record.userSymptomsText" class="diag-sym">
                  <span class="lbl">报诊描述</span>{{ detail.record.userSymptomsText }}
                </div>
                <div v-if="detail.record.aiSummaryTreatment" class="diag-sec">
                  <span class="lbl">处置建议</span>
                  <p>{{ detail.record.aiSummaryTreatment }}</p>
                </div>
                <div v-if="detail.record.aiSummaryPrevention" class="diag-sec">
                  <span class="lbl">预防 / 风险</span>
                  <p>{{ detail.record.aiSummaryPrevention }}</p>
                </div>
              </div>
            </div>

            <!-- 症状 -->
            <div v-if="detail.symptoms.length" class="block">
              <div class="block-label">症状（{{ detail.symptoms.length }}）</div>
              <div class="chips">
                <n-tag v-for="s in detail.symptoms" :key="s.id" size="small" :bordered="false" type="info">
                  {{ s.name }}
                </n-tag>
              </div>
            </div>

            <!-- 影像 -->
            <div v-if="detail.medias.length" class="block">
              <div class="block-label">影像（{{ detail.medias.length }}）</div>
              <div class="medias">
                <a
                  v-for="m in detail.medias"
                  :key="m.id"
                  :href="m.filePath"
                  target="_blank"
                  rel="noopener"
                  class="media"
                >
                  <img :src="m.filePath" :alt="m.originalName || '影像'" loading="lazy" />
                </a>
              </div>
            </div>

            <!-- 治疗记录 -->
            <div class="block">
              <div class="block-row">
                <div class="block-label">治疗记录（{{ detail.treatments.length }}）</div>
                <n-button size="tiny" type="primary" @click="openTreatmentEditor()">
                  <template #icon><n-icon><AddOutline /></n-icon></template>
                  新建治疗
                </n-button>
              </div>

              <div v-if="detail.treatments.length" class="treats">
                <div v-for="t in detail.treatments" :key="t.id" class="treat">
                  <div class="treat-head">
                    <n-tag size="tiny" round :bordered="false" :type="auditType(t.auditStatus)">
                      {{ auditText(t.auditStatus) }}
                    </n-tag>
                    <span v-if="t.prescriptionName" class="presc">处方：{{ t.prescriptionName }}</span>
                    <span class="tabular treat-time">{{ t.createdAt }}</span>
                  </div>
                  <p class="treat-body">{{ t.planContent || '（空）' }}</p>
                  <div class="treat-foot">
                    <span v-if="t.nextTreatmentDate" class="next tabular">下次 {{ t.nextTreatmentDate }}</span>
                    <div class="treat-actions">
                      <n-button v-if="t.auditStatus === 'pending'" size="tiny" type="success" text @click="approve(t)">
                        通过
                      </n-button>
                      <n-button v-if="t.auditStatus === 'pending'" size="tiny" type="warning" text @click="reject(t)">
                        驳回
                      </n-button>
                      <n-button size="tiny" text @click="openTreatmentEditor(t)">编辑</n-button>
                      <n-button size="tiny" text type="error" @click="removeTreatment(t)">删除</n-button>
                    </div>
                  </div>
                </div>
              </div>
              <n-empty v-else description="尚无治疗记录" size="small" class="empty-mini" />
            </div>

            <!-- 反馈 -->
            <div class="block">
              <div class="block-label">诊断评价</div>
              <div class="fb-row">
                <n-rate :value="fbRating" @update:value="onRate" />
                <n-input
                  v-model:value="fbComment"
                  size="small"
                  placeholder="补充意见（选填）"
                  style="flex: 1"
                />
                <n-button size="small" :disabled="!fbRating" @click="submitFb">提交</n-button>
              </div>
            </div>
          </div>
        </n-scrollbar>
      </template>
    </section>

    <!-- 治疗编辑弹窗 -->
    <n-modal v-model:show="editorOpen" preset="card" title="治疗记录" :style="{ width: '620px', maxWidth: '94vw' }">
      <n-form label-placement="top">
        <n-form-item label="从处方库选取（可选，选中后内容快照写入）">
          <n-select
            v-model:value="editorForm.prescriptionId"
            :options="prescriptionOptions"
            placeholder="搜索或直接选择处方"
            filterable
            clearable
            @update:value="onPickPrescription"
          />
        </n-form-item>
        <n-form-item label="治疗方案内容">
          <n-input
            v-model:value="editorForm.planContent"
            type="textarea"
            :rows="8"
            placeholder="记录用药、剂量、疗程等；也可从上方处方库带入后修改"
          />
        </n-form-item>
        <n-form-item label="下次治疗日期（选填）">
          <n-date-picker v-model:formatted-value="editorForm.nextTreatmentDate" value-format="yyyy-MM-dd" type="date" clearable />
        </n-form-item>
      </n-form>
      <template #footer>
        <div class="modal-foot">
          <n-button @click="editorOpen = false">取消</n-button>
          <n-button type="primary" :loading="saving" @click="saveTreatment">保存</n-button>
        </div>
      </template>
    </n-modal>

    <!-- 专家 AI 助手 -->
    <n-drawer v-model:show="chatOpen" :width="440" placement="right">
      <n-drawer-content title="专家 AI 助手" closable>
        <div class="chat">
          <div ref="chatListRef" class="chat-list">
            <div v-for="(m, i) in chatMessages" :key="i" :class="['chat-msg', m.role]">
              <span class="chat-who">{{ m.role === 'user' ? '我' : 'AI' }}</span>
              <div class="chat-bubble"><MarkdownView v-if="m.role === 'assistant'" :text="m.content" /><template v-else>{{ m.content }}</template></div>
            </div>
            <n-spin v-if="chatSending" size="small" class="chat-loading" />
          </div>
          <div class="chat-input">
            <n-input
              v-model:value="chatDraft"
              type="textarea"
              :rows="2"
              placeholder="就这份病历提问，例如：这个方案的风险点是什么？"
              @keydown.enter.exact.prevent="sendChat"
            />
            <n-button type="primary" :loading="chatSending" :disabled="!chatDraft.trim()" @click="sendChat">
              发送
            </n-button>
          </div>
        </div>
      </n-drawer-content>
    </n-drawer>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, nextTick } from 'vue'
import { useDialog, useMessage } from 'naive-ui'
import {
  SearchOutline,
  MedkitOutline,
  AddOutline,
  ChatbubblesOutline,
} from '@vicons/ionicons5'
import MarkdownView from '@/components/ui/MarkdownView.vue'
import { expertApi, type CaseDetail, type CaseSummary, type TreatmentItem } from '@/lib/api/expert'
import { prescriptionApi, type Prescription } from '@/lib/api/prescription'

const message = useMessage()
const dialog = useDialog()

const FEEDBACK_OPTIONS = [
  { label: '已评价', value: 'rated' },
  { label: '未评价', value: 'unrated' },
]

// ---- 列表 ----
const keyword = ref('')
const feedbackFilter = ref<string | null>(null)
const cases = ref<CaseSummary[]>([])
const listLoading = ref(false)
const currentId = ref<number | null>(null)

// ---- 详情 ----
const detail = ref<CaseDetail | null>(null)

// ---- 反馈 ----
const fbRating = ref(0)
const fbComment = ref('')

// ---- 治疗编辑 ----
const editorOpen = ref(false)
const saving = ref(false)
const editingId = ref<number | null>(null)
const prescriptions = ref<Prescription[]>([])
const editorForm = reactive({
  prescriptionId: null as number | null,
  planContent: '',
  nextTreatmentDate: null as string | null,
})

// ---- AI 助手 ----
const chatOpen = ref(false)
const chatDraft = ref('')
const chatSending = ref(false)
const chatMessages = ref<{ role: 'user' | 'assistant'; content: string }[]>([])
const chatListRef = ref<HTMLElement | null>(null)

const prescriptionOptions = computed(() =>
  prescriptions.value.map((p) => ({ label: p.name, value: p.id })),
)

// ---------- 列表 ----------
async function loadList() {
  listLoading.value = true
  try {
    cases.value = await expertApi.search({
      keyword: keyword.value.trim(),
      limit: 50,
      feedback: (feedbackFilter.value as 'rated' | 'unrated') || undefined,
    })
  } catch (e: any) {
    message.error(e?.message || '检索失败')
    cases.value = []
  } finally {
    listLoading.value = false
  }
}

async function openCase(id: number) {
  currentId.value = id
  try {
    detail.value = await expertApi.detail(id)
    fbRating.value = 0
    fbComment.value = ''
    chatMessages.value = []
    expertApi
      .feedback(id)
      .then((fb) => {
        if (fb) {
          fbRating.value = fb.rating || 0
          fbComment.value = fb.comment || ''
        }
      })
      .catch(() => {})
  } catch (e: any) {
    message.error(e?.message || '加载病历失败')
    detail.value = null
  }
}

// ---------- 治疗 ----------
const auditText = (s?: string) => ({ pending: '待审核', approved: '已通过', rejected: '已驳回' })[s || ''] || '—'
const auditType = (s?: string) =>
  ({ pending: 'warning', approved: 'success', rejected: 'error' })[s || ''] as any || 'default'

async function loadPrescriptions() {
  if (prescriptions.value.length) return
  try {
    prescriptions.value = await prescriptionApi.list()
  } catch {
    /* 处方库为空或接口失败不阻塞 */
  }
}

function openTreatmentEditor(t?: TreatmentItem) {
  loadPrescriptions()
  editingId.value = t?.id ?? null
  editorForm.prescriptionId = t?.prescriptionId ?? null
  editorForm.planContent = t?.planContent ?? ''
  editorForm.nextTreatmentDate = t?.nextTreatmentDate ?? null
  editorOpen.value = true
}

function onPickPrescription(id: number | null) {
  if (!id) return
  const p = prescriptions.value.find((x) => x.id === id)
  if (p) editorForm.planContent = `【${p.name}】\n${p.content}`
}

async function saveTreatment() {
  if (!detail.value) return
  if (!editorForm.planContent.trim()) {
    message.warning('请填写治疗方案内容')
    return
  }
  saving.value = true
  try {
    if (editingId.value) {
      await expertApi.updateTreatment({
        treatmentId: editingId.value,
        plan_content: editorForm.planContent,
        prescription_id: editorForm.prescriptionId,
        next_treatment_date: editorForm.nextTreatmentDate,
      })
      message.success('治疗记录已更新')
    } else {
      await expertApi.createTreatment({
        recordId: detail.value.record.id,
        planContent: editorForm.planContent,
        prescriptionId: editorForm.prescriptionId,
      })
      message.success('治疗记录已创建（待审核）')
    }
    editorOpen.value = false
    await openCase(detail.value.record.id)
  } catch (e: any) {
    message.error(e?.message || '保存失败')
  } finally {
    saving.value = false
  }
}

async function approve(t: TreatmentItem) {
  try {
    await expertApi.approveTreatment(t.id)
    message.success('已通过')
    if (detail.value) await openCase(detail.value.record.id)
  } catch (e: any) {
    message.error(e?.message || '操作失败')
  }
}

async function reject(t: TreatmentItem) {
  try {
    await expertApi.rejectTreatment(t.id)
    message.success('已驳回')
    if (detail.value) await openCase(detail.value.record.id)
  } catch (e: any) {
    message.error(e?.message || '操作失败')
  }
}

function removeTreatment(t: TreatmentItem) {
  dialog.warning({
    title: '删除治疗记录',
    content: '删除后不可恢复，确定继续吗？',
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await expertApi.deleteTreatment(t.id)
        message.success('已删除')
        if (detail.value) await openCase(detail.value.record.id)
      } catch (e: any) {
        message.error(e?.message || '删除失败')
      }
    },
  })
}

// ---------- 反馈 ----------
function onRate(v: number) {
  fbRating.value = v
}

async function submitFb() {
  if (!detail.value || !fbRating.value) return
  try {
    await expertApi.submitFeedback({
      record_id: detail.value.record.id,
      rating: fbRating.value,
      comment: fbComment.value,
    })
    message.success('评价已提交')
    await loadList()
  } catch (e: any) {
    message.error(e?.message || '提交失败')
  }
}

// ---------- AI 助手 ----------
async function sendChat() {
  const text = chatDraft.value.trim()
  if (!text || chatSending.value || !detail.value) return
  chatDraft.value = ''
  chatMessages.value.push({ role: 'user', content: text })
  chatSending.value = true
  try {
    const res = await expertApi.chat({
      recordId: detail.value.record.id,
      message: text,
      history: chatMessages.value.slice(0, -1).map((m) => ({ role: m.role, content: m.content })),
    })
    chatMessages.value.push({
      role: 'assistant',
      content: res.reply || res.answer || res.message || '（无回复）',
    })
  } catch (e: any) {
    chatMessages.value.push({ role: 'assistant', content: `调用失败：${e?.message || '未知错误'}` })
  } finally {
    chatSending.value = false
    await nextTick()
    if (chatListRef.value) chatListRef.value.scrollTop = chatListRef.value.scrollHeight
  }
}

onMounted(loadList)
</script>

<style scoped>
.expert {
  display: grid;
  grid-template-columns: 320px minmax(0, 1fr);
  gap: var(--space-4);
  height: calc(100vh - 56px - var(--space-6) * 2);
  min-height: 520px;
}

/* ---- 左：列表 ---- */
.side {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  min-height: 0;
}

.side-head {
  display: flex;
  gap: var(--space-2);
}

.side-list {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.case {
  width: 100%;
  text-align: left;
  padding: var(--space-3);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  background: var(--surface);
  cursor: pointer;
  margin-bottom: var(--space-2);
  transition: all var(--dur) var(--ease-out);
}

.case:hover {
  border-color: var(--brand-300);
  box-shadow: var(--shadow-2);
  transform: translateY(-1px);
}

.case.active {
  border-color: var(--brand-500);
  background: var(--brand-50);
  box-shadow: var(--shadow-2);
}

.case-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 4px;
}

.case-sheep {
  font-weight: 700;
  font-size: var(--text-base);
  color: var(--text);
}

.case-diag {
  font-size: var(--text-sm);
  color: var(--text-muted);
  margin-bottom: 6px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.case-foot {
  display: flex;
  justify-content: space-between;
  font-size: var(--text-xs);
  color: var(--text-faint);
}

.case-time {
  margin-top: 2px;
  font-size: var(--text-xs);
  color: var(--text-faint);
}

.mono {
  font-variant-numeric: tabular-nums;
}

/* ---- 右：详情 ---- */
.detail {
  display: flex;
  flex-direction: column;
  min-height: 0;
  border-radius: var(--radius-md);
  background: var(--surface);
  border: 1px solid var(--border);
  box-shadow: var(--shadow-2);
  overflow: hidden;
}

.placeholder {
  margin: auto;
  text-align: center;
  color: var(--text-faint);
  font-size: var(--text-sm);
}

.ph-icon {
  color: var(--border-strong);
  margin-bottom: var(--space-2);
}

.d-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  padding: var(--space-4);
  border-bottom: 1px solid var(--border);
}

.d-title {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  min-width: 0;
}

.d-title h2 {
  margin: 0;
  font-size: var(--text-lg);
  font-weight: 700;
  color: var(--text);
}

.d-no {
  font-size: var(--text-xs);
  color: var(--text-faint);
}

.d-body {
  flex: 1;
  min-height: 0;
}

.d-inner {
  padding: var(--space-4);
  display: flex;
  flex-direction: column;
  gap: var(--space-5);
}

.block {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.block-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.block-label {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--text-faint);
  letter-spacing: 0.02em;
}

/* 诊断卡 */
.diag-card {
  padding: var(--space-4);
  border-radius: var(--radius-sm);
  background: var(--grad-brand-soft);
  border: 1px solid var(--brand-100);
}

.diag-main {
  margin: 0 0 var(--space-3);
  font-size: var(--text-md);
  font-weight: 650;
  color: var(--brand-900);
}

.diag-sym {
  font-size: var(--text-sm);
  color: var(--text-muted);
  line-height: 1.7;
  margin-bottom: var(--space-3);
}

.diag-sec {
  margin-top: var(--space-2);
}

.diag-sec p {
  margin: 4px 0 0;
  font-size: var(--text-sm);
  line-height: 1.8;
  color: var(--text-muted);
  white-space: pre-wrap;
}

.lbl {
  display: inline-block;
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--brand-700);
  margin-right: var(--space-2);
}

/* chips */
.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

/* 影像 */
.medias {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.media {
  width: 88px;
  height: 88px;
  border-radius: var(--radius-sm);
  overflow: hidden;
  border: 1px solid var(--border);
  transition: all var(--dur) var(--ease);
}

.media:hover {
  border-color: var(--brand-400);
  box-shadow: var(--shadow-2);
}

.media img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

/* 治疗 */
.treats {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.treat {
  padding: var(--space-3);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  background: var(--surface-raised);
}

.treat-head {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  margin-bottom: var(--space-2);
  font-size: var(--text-xs);
  color: var(--text-faint);
}

.presc {
  color: var(--brand-700);
  font-weight: 500;
}

.treat-time {
  margin-left: auto;
}

.treat-body {
  margin: 0;
  font-size: var(--text-sm);
  line-height: 1.8;
  color: var(--text);
  white-space: pre-wrap;
}

.treat-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: var(--space-2);
}

.next {
  font-size: var(--text-xs);
  color: var(--warning);
}

.treat-actions {
  display: flex;
  gap: var(--space-2);
}

/* 反馈 */
.fb-row {
  display: flex;
  align-items: center;
  gap: var(--space-3);
}

/* 弹窗 */
.modal-foot {
  display: flex;
  justify-content: flex-end;
  gap: var(--space-2);
}

/* AI 助手 */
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

.empty,
.empty-mini {
  padding: var(--space-6) 0;
}

@media (max-width: 1024px) {
  .expert {
    grid-template-columns: 1fr;
    grid-template-rows: auto minmax(0, 1fr);
  }
  .side-list {
    max-height: 220px;
  }
}
</style>
