<!-- 知识库：展示后端真实技能清单 + 知识图谱状态（非假数据） -->
<template>
  <div class="kb">
    <!-- 图谱状态 -->
    <div class="status">
      <div class="stat">
        <span class="stat-value tabular">{{ health?.diseases ?? '—' }}</span>
        <span class="stat-label">疾病节点</span>
      </div>
      <div class="stat">
        <span class="stat-value tabular">{{ health?.database ?? '—' }}</span>
        <span class="stat-label">图库</span>
      </div>
      <div class="stat">
        <n-tag :type="health?.mysql ? 'success' : 'error'" size="small" round :bordered="false">
          MySQL
        </n-tag>
      </div>
      <div class="stat">
        <n-tag :type="health?.ok ? 'success' : 'error'" size="small" round :bordered="false">
          {{ health?.ok ? '图库连通' : '图库不可用' }}
        </n-tag>
      </div>
    </div>

    <!-- 技能清单 -->
    <div class="card">
      <header class="card-head">
        <div>
          <h2 class="card-title">技能与 SOP 清单</h2>
          <p class="card-sub">来自后端 <code>GET /v1/skills</code> 的真实声明，按业务场景分组</p>
        </div>
        <n-input v-model:value="keyword" placeholder="筛选技能" clearable size="small" style="width: 200px">
          <template #prefix><n-icon><SearchOutline /></n-icon></template>
        </n-input>
      </header>

      <n-spin :show="loading">
        <div class="skills">
          <div v-for="s in filtered" :key="s.id" class="skill">
            <div class="skill-top">
              <span class="skill-id mono">{{ s.id }}</span>
              <span class="skill-name">{{ s.name || s.title || s.id }}</span>
              <n-tag v-if="s.herd_scope" size="tiny" :bordered="false" round>{{ s.herd_scope }}</n-tag>
            </div>
            <p v-if="s.description" class="skill-desc">{{ s.description }}</p>
            <div v-if="s.sop_nodes || s.nodes" class="skill-meta">
              <span class="meta-label">SOP 节点</span>
              <span class="meta-value">{{ (s.sop_nodes || s.nodes || []).join(' → ') }}</span>
            </div>
            <div v-if="s.tools?.length" class="skill-meta">
              <span class="meta-label">可用工具</span>
              <span class="meta-value">{{ s.tools.join('、') }}</span>
            </div>
          </div>
          <n-empty v-if="!loading && !filtered.length" description="没有匹配的技能" />
        </div>
      </n-spin>
    </div>

    <!-- 测试数据清理（仅管理员） -->
    <div class="card">
      <header class="card-head">
        <div>
          <h2 class="card-title">测试数据清理</h2>
          <p class="card-sub">
            清空会话、轮次、病历、处置与评价；用户、处方库与图谱不受影响
          </p>
        </div>
        <n-button type="error" secondary :loading="clearing" :disabled="!isAdmin" @click="onClear">
          清理测试数据
        </n-button>
      </header>
      <p class="card-sub">
        {{ isAdmin ? '仅用于演示前清库，操作不可撤销。' : '仅管理员可执行；当前账号无权限。' }}
      </p>
      <p v-if="lastClear" class="card-sub">上次清理：{{ lastClear }}</p>
    </div>

    <n-alert type="info" :bordered="false" class="tip">
      疾病画像、症状权重等完整知识内容在仓库 <code>data/profiles/</code> 与 <code>data/kg/</code> 下维护；
      后端目前只暴露技能清单与图谱健康状态，未提供疾病条目的增删改接口。
    </n-alert>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useDialog, useMessage } from 'naive-ui'
import { SearchOutline } from '@vicons/ionicons5'
import { getRole, request } from '@/lib/api/client'

interface SkillRow {
  id: string
  name?: string
  title?: string
  description?: string
  herd_scope?: string
  sop_nodes?: string[]
  nodes?: string[]
  tools?: string[]
}

interface HealthPayload {
  ok?: boolean
  database?: string
  diseases?: number
  mysql?: boolean
  version?: string
}

const loading = ref(false)
const skills = ref<SkillRow[]>([])
const keyword = ref('')
const health = ref<HealthPayload | null>(null)

const dialog = useDialog()
const message = useMessage()
const isAdmin = computed(() => getRole() === 'admin')
const clearing = ref(false)
const lastClear = ref('')

const filtered = computed(() => {
  const k = keyword.value.trim().toLowerCase()
  if (!k) return skills.value
  return skills.value.filter((s) =>
    [s.id, s.name, s.title, s.description].filter(Boolean).some((v) => String(v).toLowerCase().includes(k)),
  )
})

async function loadHealth() {
  try {
    // /v1/readyz 是扁平结构：{mysql, neo4j, graph_database, disease_count, status}
    const data = await request<Record<string, any>>('/v1/readyz')
    health.value = {
      ok: data.status === 'ok' || (!!data.mysql && !!data.neo4j),
      database: data.graph_database,
      diseases: data.disease_count,
      mysql: !!data.mysql,
    }
  } catch {
    health.value = { ok: false }
  }
}

async function loadSkills() {
  loading.value = true
  try {
    const data = await request<{ count: number; items: SkillRow[] }>('/v1/skills')
    skills.value = data.items || []
  } catch {
    skills.value = []
  } finally {
    loading.value = false
  }
}

function onClear() {
  dialog.warning({
    title: '清理测试数据',
    content: '将删除全部会话、轮次、病历、处置与评价，且不可恢复。确认继续？',
    positiveText: '确认清理',
    negativeText: '取消',
    onPositiveClick: async () => {
      clearing.value = true
      try {
        const res = await request<{ deleted?: Record<string, number> }>(
          '/v1/system/reset-test-data',
          { method: 'POST', body: { confirm: true } },
        )
        const total = Object.values(res.deleted || {}).reduce((a, b) => a + b, 0)
        lastClear.value = `${new Date().toLocaleString()}，删除 ${total} 条`
        message.success(`已清理 ${total} 条记录`)
        loadHealth()
      } catch (e: any) {
        message.error(e?.message || '清理失败')
      } finally {
        clearing.value = false
      }
    },
  })
}

onMounted(() => {
  loadHealth()
  loadSkills()
})
</script>

<style scoped>
.kb {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}

/* 状态条 */
.status {
  display: flex;
  align-items: center;
  gap: var(--space-5);
  padding: var(--space-4);
  border-radius: var(--radius-md);
  background: var(--surface-glass);
  backdrop-filter: blur(12px) saturate(1.4);
  border: 1px solid var(--border-soft);
  box-shadow: var(--shadow-1);
  flex-wrap: wrap;
}

.stat {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.stat-value {
  font-size: var(--text-lg);
  font-weight: 700;
  color: var(--brand-700);
  line-height: 1.2;
}

.stat-label {
  font-size: var(--text-xs);
  color: var(--text-faint);
}

/* 卡片 */
.card {
  padding: var(--space-5);
  border-radius: var(--radius-md);
  background: var(--surface);
  border: 1px solid var(--border);
  box-shadow: var(--shadow-2);
}

.card-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-4);
  margin-bottom: var(--space-4);
  flex-wrap: wrap;
}

.card-title {
  margin: 0 0 4px;
  font-size: var(--text-md);
  font-weight: 650;
  color: var(--text);
}

.card-sub {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--text-faint);
}

.card-sub code,
.tip code {
  padding: 1px 5px;
  border-radius: var(--radius-sm);
  background: var(--surface-sunken);
  font-size: 0.92em;
}

/* 技能列表 */
.skills {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
  gap: var(--space-3);
}

.skill {
  padding: var(--space-4);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  background: var(--surface-raised);
  transition: all var(--dur) var(--ease-out);
}

.skill:hover {
  border-color: var(--brand-300);
  box-shadow: var(--shadow-2);
  transform: translateY(-1px);
}

.skill-top {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  margin-bottom: var(--space-2);
}

.skill-id {
  font-size: var(--text-xs);
  font-weight: 700;
  color: var(--brand-700);
  background: var(--brand-50);
  padding: 1px 7px;
  border-radius: var(--radius-sm);
}

.skill-name {
  font-size: var(--text-base);
  font-weight: 600;
  color: var(--text);
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.skill-desc {
  margin: 0 0 var(--space-2);
  font-size: var(--text-sm);
  line-height: 1.7;
  color: var(--text-muted);
}

.skill-meta {
  display: flex;
  gap: var(--space-2);
  font-size: var(--text-xs);
  line-height: 1.7;
  color: var(--text-faint);
}

.meta-label {
  flex: 0 0 auto;
  font-weight: 600;
}

.meta-value {
  flex: 1;
  min-width: 0;
  word-break: break-word;
}

.tip {
  border-radius: var(--radius-md);
  font-size: var(--text-sm);
}

.mono {
  font-variant-numeric: tabular-nums;
}
</style>
