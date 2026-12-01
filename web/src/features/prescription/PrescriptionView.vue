<!-- 处方库管理：搜索 + 表格 + 增删改 -->
<template>
  <div class="presc">
    <header class="bar">
      <div class="bar-left">
        <n-input
          v-model:value="keyword"
          placeholder="搜索处方名称或内容"
          clearable
          style="width: 280px"
          @keyup.enter="load"
        >
          <template #prefix><n-icon><SearchOutline /></n-icon></template>
        </n-input>
        <n-button :loading="loading" @click="load">查询</n-button>
      </div>
      <n-button type="primary" @click="openEditor()">
        <template #icon><n-icon><AddOutline /></n-icon></template>
        新建处方
      </n-button>
    </header>

    <div class="table-card">
      <n-data-table
        :columns="columns"
        :data="rows"
        :loading="loading"
        :row-key="(r: Prescription) => r.id"
        :bordered="false"
        :single-line="false"
      />
      <div v-if="!loading && !rows.length" class="empty">
        <n-empty description="还没有处方，点右上角新建" />
      </div>
    </div>

    <n-modal
      v-model:show="editorOpen"
      preset="card"
      :title="editingId ? '编辑处方' : '新建处方'"
      :style="{ width: '620px', maxWidth: '94vw' }"
    >
      <n-form label-placement="top">
        <n-form-item label="处方名称（必填）">
          <n-input v-model:value="form.name" placeholder="如：瘤胃积食·消导方" />
        </n-form-item>
        <div class="grid2">
          <n-form-item label="大类（选填）">
            <n-input v-model:value="form.category_big" placeholder="如：消化系统" />
          </n-form-item>
          <n-form-item label="小类（选填）">
            <n-input v-model:value="form.category_small" placeholder="如：瘤胃疾病" />
          </n-form-item>
        </div>
        <n-form-item label="内容（必填）">
          <n-input
            v-model:value="form.content"
            type="textarea"
            :rows="10"
            placeholder="药名、剂量、用法、疗程；专家工作台可一键带入治疗记录"
          />
        </n-form-item>
      </n-form>
      <template #footer>
        <div class="modal-foot">
          <n-button @click="editorOpen = false">取消</n-button>
          <n-button type="primary" :loading="saving" @click="save">保存</n-button>
        </div>
      </template>
    </n-modal>
  </div>
</template>

<script setup lang="ts">
import { h, onMounted, reactive, ref } from 'vue'
import { NButton, NTag, useDialog, useMessage, type DataTableColumns } from 'naive-ui'
import { SearchOutline, AddOutline } from '@vicons/ionicons5'
import { prescriptionApi, type Prescription } from '@/lib/api/prescription'

const message = useMessage()
const dialog = useDialog()

const rows = ref<Prescription[]>([])
const loading = ref(false)
const keyword = ref('')

const editorOpen = ref(false)
const saving = ref(false)
const editingId = ref<number | null>(null)
const form = reactive({
  name: '',
  content: '',
  category_big: '',
  category_small: '',
})

const columns: DataTableColumns<Prescription> = [
  { title: '处方名称', key: 'name', width: 200, render: (r) => h('strong', null, r.name) },
  {
    title: '分类',
    key: 'category',
    width: 190,
    render: (r) => {
      const parts = [r.category_big, r.category_small].filter(Boolean)
      if (!parts.length) return h('span', { style: 'color: var(--text-faint)' }, '—')
      return h(
        NTag,
        { size: 'small', bordered: false, round: true },
        { default: () => parts.join(' / ') },
      )
    },
  },
  {
    title: '内容',
    key: 'content',
    ellipsis: { tooltip: true },
    render: (r) => r.content,
  },
  {
    title: '操作',
    key: 'actions',
    width: 130,
    align: 'right',
    render: (r) =>
      h('div', { style: 'display:flex;gap:4px;justify-content:flex-end' }, [
        h(NButton, { size: 'tiny', text: true, onClick: () => openEditor(r) }, { default: () => '编辑' }),
        h(
          NButton,
          { size: 'tiny', text: true, type: 'error', onClick: () => remove(r) },
          { default: () => '删除' },
        ),
      ]),
  },
]

async function load() {
  loading.value = true
  try {
    rows.value = await prescriptionApi.list(keyword.value.trim())
  } catch (e: any) {
    message.error(e?.message || '加载失败')
    rows.value = []
  } finally {
    loading.value = false
  }
}

function openEditor(p?: Prescription) {
  editingId.value = p?.id ?? null
  form.name = p?.name ?? ''
  form.content = p?.content ?? ''
  form.category_big = p?.category_big ?? ''
  form.category_small = p?.category_small ?? ''
  editorOpen.value = true
}

async function save() {
  if (!form.name.trim() || !form.content.trim()) {
    message.warning('处方名称与内容都要填写')
    return
  }
  saving.value = true
  try {
    const payload = {
      name: form.name.trim(),
      content: form.content,
      category_big: form.category_big || null,
      category_small: form.category_small || null,
    }
    if (editingId.value) {
      await prescriptionApi.update(editingId.value, payload)
      message.success('已更新')
    } else {
      await prescriptionApi.create(payload)
      message.success('已创建')
    }
    editorOpen.value = false
    await load()
  } catch (e: any) {
    message.error(e?.message || '保存失败')
  } finally {
    saving.value = false
  }
}

function remove(p: Prescription) {
  dialog.warning({
    title: '删除处方',
    content: `确定删除「${p.name}」吗？已引用它的治疗记录不受影响（内容是快照）。`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await prescriptionApi.remove(p.id)
        message.success('已删除')
        await load()
      } catch (e: any) {
        message.error(e?.message || '删除失败')
      }
    },
  })
}

onMounted(load)
</script>

<style scoped>
.presc {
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
  background: var(--surface-glass);
  backdrop-filter: blur(12px) saturate(1.4);
  border: 1px solid var(--border-soft);
  box-shadow: var(--shadow-1);
  flex-wrap: wrap;
}

.bar-left {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.table-card {
  border-radius: var(--radius-md);
  background: var(--surface);
  border: 1px solid var(--border);
  box-shadow: var(--shadow-2);
  overflow: hidden;
}

.empty {
  padding: var(--space-10) 0;
}

.grid2 {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0 var(--space-4);
}

.modal-foot {
  display: flex;
  justify-content: flex-end;
  gap: var(--space-2);
}
</style>
