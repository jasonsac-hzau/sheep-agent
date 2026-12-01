<!-- 问诊记录：筛选 + 表格 + 回放 -->
<template>
  <div class="records">
    <header class="bar">
      <div class="bar-left">
        <n-input
          v-model:value="keyword"
          placeholder="搜索羊号 / 问诊编号"
          clearable
          style="width: 240px"
          @keyup.enter="reload"
        >
          <template #prefix><n-icon><SearchOutline /></n-icon></template>
        </n-input>
        <n-select
          v-model:value="status"
          :options="STATUS_OPTIONS"
          placeholder="全部状态"
          clearable
          style="width: 140px"
          @update:value="reload"
        />
        <n-checkbox v-model:checked="mine" @update:checked="reload">仅看我的</n-checkbox>
      </div>
      <n-button type="primary" :loading="loading" @click="reload">
        <template #icon><n-icon><SearchOutline /></n-icon></template>
        查询
      </n-button>
    </header>

    <div class="table-card">
      <n-data-table
        :columns="columns"
        :data="rows"
        :loading="loading"
        :row-key="(r: SessionSummary) => r.id"
        :row-props="rowProps"
        :bordered="false"
        :single-line="false"
        size="medium"
      />
      <div class="pager">
        <n-pagination
          v-model:page="page"
          v-model:page-size="size"
          :item-count="total"
          :page-sizes="[10, 20, 50]"
          show-size-picker
          show-quick-jumper
          @update:page="load"
          @update:page-size="onSizeChange"
        >
          <template #prefix="{ itemCount }">共 {{ itemCount }} 条</template>
        </n-pagination>
      </div>
    </div>

    <ReplayDrawer ref="drawerRef" v-model:show="drawerShow" :session="current" />
  </div>
</template>

<script setup lang="ts">
import { h, onMounted, ref } from 'vue'
import { useMessage, type DataTableColumns } from 'naive-ui'
import { SearchOutline } from '@vicons/ionicons5'
import ReplayDrawer from './components/ReplayDrawer.vue'
import { consultApi, type SessionSummary } from '@/lib/api/consultation'

const message = useMessage()

const STATUS_OPTIONS = [
  { label: '进行中', value: 'draft' },
  { label: '已保存', value: 'saved' },
  { label: '已放弃', value: 'abandoned' },
]

const STATUS_TEXT: Record<string, string> = {
  draft: '进行中',
  saved: '已保存',
  abandoned: '已放弃',
}

const rows = ref<SessionSummary[]>([])
const total = ref(0)
const page = ref(1)
const size = ref(20)
const keyword = ref('')
const status = ref<string | null>(null)
const mine = ref(false)
const loading = ref(false)

const drawerShow = ref(false)
const current = ref<SessionSummary | null>(null)
const drawerRef = ref<InstanceType<typeof ReplayDrawer> | null>(null)

const columns: DataTableColumns<SessionSummary> = [
  {
    title: '问诊编号',
    key: 'session_no',
    width: 196,
    render: (r) => h('span', { class: 'cell-id' }, r.session_no),
  },
  {
    title: '羊号',
    key: 'sheep_id',
    width: 104,
    render: (r) =>
      r.sheep_id ? h('span', { class: 'cell-strong' }, r.sheep_id) : h('span', { class: 'cell-null' }, '—'),
  },
  {
    title: '创建人',
    key: 'created_by_name',
    width: 116,
    ellipsis: { tooltip: true },
    render: (r) => r.created_by_name || h('span', { class: 'cell-null' }, '—'),
  },
  {
    title: '轮数',
    key: 'turn_count',
    width: 68,
    align: 'center',
    render: (r) => h('span', { class: 'cell-num' }, String(r.turn_count ?? 0)),
  },
  {
    title: '状态',
    key: 'status',
    width: 92,
    render: (r) =>
      h('span', { class: ['pill', r.status || 'default'] }, [
        h('i', { class: 'dot' }),
        STATUS_TEXT[r.status || ''] || r.status || '—',
      ]),
  },
  {
    title: '模式',
    key: 'run_mode',
    width: 64,
    align: 'center',
    render: (r) =>
      r.run_mode
        ? h('span', { class: 'mode-badge' }, r.run_mode)
        : h('span', { class: 'cell-null' }, '—'),
  },
  {
    title: '开始时间',
    key: 'started_at',
    width: 158,
    render: (r) => h('span', { class: 'cell-num' }, r.started_at || '—'),
  },
  {
    title: '结束时间',
    key: 'ended_at',
    width: 158,
    render: (r) =>
      r.ended_at ? h('span', { class: 'cell-num' }, r.ended_at) : h('span', { class: 'cell-null' }, '—'),
  },
  {
    title: '关联病历',
    key: 'diagnosis_no',
    minWidth: 140,
    ellipsis: { tooltip: true },
    render: (r) =>
      r.diagnosis_no ? h('span', { class: 'cell-id' }, r.diagnosis_no) : h('span', { class: 'cell-null' }, '—'),
  },
]

function rowProps(row: SessionSummary) {
  return {
    style: 'cursor: pointer;',
    onClick: () => openDetail(row),
  }
}

function openDetail(row: SessionSummary) {
  current.value = row
  drawerShow.value = true
  drawerRef.value?.load(row.id)
}

async function load() {
  loading.value = true
  try {
    const data = await consultApi.list({
      page: page.value,
      size: size.value,
      status: status.value || '',
      sheep_id: keyword.value.trim(),
      mine: mine.value,
    })
    rows.value = data.items || []
    total.value = data.total || 0
  } catch (e: any) {
    message.error(e?.message || '查询失败')
    rows.value = []
    total.value = 0
  } finally {
    loading.value = false
  }
}

function reload() {
  page.value = 1
  load()
}

function onSizeChange() {
  page.value = 1
  load()
}

onMounted(load)
</script>

<style scoped>
.records {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}

.bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-4);
  padding: var(--space-3) var(--space-4);
  border-radius: var(--radius-md);
  background: var(--bg-surface);
  border: 1px solid var(--border-subtle);
  box-shadow: var(--shadow-1);
  flex-wrap: wrap;
}

.bar-left {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  flex-wrap: wrap;
}

.table-card {
  border-radius: var(--radius-md);
  background: var(--bg-surface);
  border: 1px solid var(--border-subtle);
  box-shadow: var(--shadow-1);
  overflow: hidden;
}

.pager {
  display: flex;
  justify-content: flex-end;
  padding: var(--space-2) var(--space-4);
  border-top: 1px solid var(--border-subtle);
  background: var(--bg-surface);
}

/* ---- 表格：紧凑行高 + 克制的表头 + 明确的 hover ---- */
:deep(.n-data-table-th) {
  height: 38px;
  padding: 0 12px !important;
  background: var(--bg-subtle) !important;
  font-size: 12px !important;
  font-weight: 600 !important;
  letter-spacing: 0.02em;
  color: var(--text-tertiary) !important;
  border-bottom: 1px solid var(--border-default) !important;
}

:deep(.n-data-table-td) {
  height: 40px;
  padding: 0 12px !important;
  font-size: 13px !important;
  color: var(--text-secondary);
  border-bottom: 1px solid var(--border-subtle) !important;
}

:deep(.n-data-table-tr:last-child .n-data-table-td) {
  border-bottom: none !important;
}

:deep(.n-data-table-tbody .n-data-table-tr:hover .n-data-table-td) {
  background: var(--bg-hover) !important;
}

:deep(.n-data-table-tbody .n-data-table-tr) {
  cursor: pointer;
}

/* ---- 单元格语义样式 ---- */
:deep(.cell-id) {
  font-variant-numeric: tabular-nums;
  font-size: 12.5px;
  color: var(--text-secondary);
  letter-spacing: -0.005em;
}

:deep(.cell-strong) {
  font-weight: 600;
  color: var(--text-primary);
}

:deep(.cell-num) {
  font-variant-numeric: tabular-nums;
  font-size: 12.5px;
  color: var(--text-tertiary);
}

:deep(.cell-null) {
  color: var(--border-strong);
}

/* 状态胶囊：柔和底 + 圆点，不用大色块 */
:deep(.pill) {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 2px 9px 2px 7px;
  border-radius: var(--radius-full);
  font-size: 12px;
  font-weight: 500;
  line-height: 1.6;
}

:deep(.pill .dot) {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: currentColor;
  flex: 0 0 5px;
}

:deep(.pill.saved) {
  background: var(--success-bg);
  color: var(--success);
}

:deep(.pill.draft) {
  background: var(--warning-bg);
  color: var(--warning);
}

:deep(.pill.abandoned),
:deep(.pill.default) {
  background: var(--bg-subtle);
  color: var(--text-tertiary);
}

/* 模式徽标：等宽小方块 */
:deep(.mode-badge) {
  display: inline-grid;
  place-items: center;
  min-width: 22px;
  height: 20px;
  padding: 0 5px;
  border-radius: 5px;
  background: var(--bg-subtle);
  border: 1px solid var(--border-subtle);
  font-size: 11.5px;
  font-weight: 700;
  color: var(--text-tertiary);
}
</style>
