<!-- 登录 / 注册：左侧品牌区 + 右侧表单，支持明暗主题 -->
<template>
  <div class="login-root">
    <div class="login-card">
      <!-- 左：品牌 -->
      <aside class="brand">
        <div class="brand-mark">
          <n-icon :size="26"><PawOutline /></n-icon>
        </div>
        <h1 class="brand-title">羊病智能诊断</h1>
        <p class="brand-sub">Skill / SOP 分层的兽医辅助决策系统</p>
        <ul class="brand-points">
          <li>三档输出：方向级 → 候选级 → 结论级</li>
          <li>七段式病历：结论、依据、鉴别、处置</li>
          <li>用药可溯源：药名剂量回查知识图谱</li>
        </ul>
        <p class="brand-foot">本系统仅辅助诊断，最终判断请结合临床</p>
      </aside>

      <!-- 右：表单 -->
      <main class="form-pane">
        <header class="form-head">
          <h2>{{ isRegister ? '创建账号' : '登录' }}</h2>
          <n-button quaternary circle size="small" @click="toggleTheme" :title="isDark ? '切到浅色' : '切到深色'">
            <template #icon>
              <n-icon><SunnyOutline v-if="isDark" /><MoonOutline v-else /></n-icon>
            </template>
          </n-button>
        </header>

        <n-form ref="formRef" :model="form" :rules="rules" label-placement="top" size="large" @submit.prevent="submit">
          <n-form-item label="用户名" path="username">
            <n-input v-model:value="form.username" placeholder="请输入用户名" :input-props="{ autocomplete: 'username' }">
              <template #prefix><n-icon><PersonOutline /></n-icon></template>
            </n-input>
          </n-form-item>

          <n-form-item v-if="isRegister" label="显示名称" path="display_name">
            <n-input v-model:value="form.display_name" placeholder="选填，如「张兽医」" />
          </n-form-item>

          <n-form-item label="密码" path="password">
            <n-input
              v-model:value="form.password"
              type="password"
              show-password-on="click"
              placeholder="请输入密码"
              :input-props="{ autocomplete: isRegister ? 'new-password' : 'current-password' }"
              @keyup.enter="submit"
            >
              <template #prefix><n-icon><LockClosedOutline /></n-icon></template>
            </n-input>
          </n-form-item>

          <n-form-item v-if="isRegister" label="确认密码" path="confirm">
            <n-input
              v-model:value="form.confirm"
              type="password"
              show-password-on="click"
              placeholder="请再次输入密码"
              @keyup.enter="submit"
            />
          </n-form-item>

          <n-button type="primary" block size="large" :loading="loading" attr-type="submit" class="submit">
            {{ isRegister ? '注册并登录' : '登录' }}
          </n-button>
        </n-form>

        <footer class="form-foot">
          <n-button text type="primary" size="small" @click="toggle">
            {{ isRegister ? '已有账号？返回登录' : '还没有账号？立即注册' }}
          </n-button>
          <p v-if="isRegister" class="foot-hint">自助注册为普通用户；专家权限由管理员分配</p>
        </footer>
      </main>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useMessage, type FormInst, type FormRules } from 'naive-ui'
import {
  PawOutline,
  PersonOutline,
  LockClosedOutline,
  SunnyOutline,
  MoonOutline,
} from '@vicons/ionicons5'
import { authApi } from '@/lib/api/auth'
import { saveAuth } from '@/lib/api/client'
import { useTheme } from '@/design/useTheme'

const router = useRouter()
const route = useRoute()
const message = useMessage()
const { isDark, toggle: toggleTheme } = useTheme()

const loading = ref(false)
const isRegister = ref(false)
const formRef = ref<FormInst | null>(null)

const form = reactive({
  username: '',
  password: '',
  confirm: '',
  display_name: '',
})

const rules = computed<FormRules>(() => {
  const base: FormRules = {
    username: [{ required: true, message: '请输入用户名', trigger: ['blur', 'input'] }],
    password: [{ required: true, message: '请输入密码', trigger: ['blur', 'input'] }],
  }
  if (!isRegister.value) return base
  return {
    username: [
      { required: true, message: '请输入用户名', trigger: ['blur', 'input'] },
      { min: 3, max: 32, message: '长度 3–32 位', trigger: 'blur' },
    ],
    password: [
      { required: true, message: '请输入密码', trigger: ['blur', 'input'] },
      { min: 8, message: '密码至少 8 位', trigger: 'blur' },
    ],
    confirm: [
      { required: true, message: '请再次输入密码', trigger: ['blur', 'input'] },
      {
        validator: (_r, value: string) => value === form.password,
        message: '两次输入的密码不一致',
        trigger: ['blur', 'input'],
      },
    ],
  }
})

function toggle() {
  isRegister.value = !isRegister.value
  form.password = ''
  form.confirm = ''
}

function afterSuccess(data: { token: string; user?: Record<string, any> }, tip: string) {
  saveAuth(data)
  message.success(`${tip}（${data.user?.display_name || data.user?.username || form.username}）`)
  router.replace((route.query.redirect as string) || '/')
}

async function submit() {
  if (loading.value) return
  try {
    await formRef.value?.validate()
  } catch {
    return
  }
  loading.value = true
  try {
    if (isRegister.value) {
      afterSuccess(await authApi.register(form.username.trim(), form.password, form.display_name.trim()), '注册成功')
    } else {
      afterSuccess(await authApi.login(form.username.trim(), form.password), '登录成功')
    }
  } catch (e: any) {
    message.error(
      e?.status === 401 ? '用户名或密码错误' : e?.message || '无法连接服务，请稍后重试',
    )
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-root {
  min-height: 100vh;
  display: grid;
  place-items: center;
  padding: var(--space-6);
  background:
    radial-gradient(1200px 600px at 15% -10%, var(--brand-100), transparent 60%),
    radial-gradient(900px 500px at 110% 110%, var(--brand-50), transparent 55%),
    var(--surface-sunken);
}

.login-card {
  width: min(920px, 100%);
  display: grid;
  grid-template-columns: 1.05fr 1fr;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-3);
  overflow: hidden;
}

/* ---- 左：品牌 ---- */
.brand {
  padding: var(--space-10) var(--space-8);
  background: linear-gradient(160deg, var(--brand-700), var(--brand-600) 55%, var(--brand-500));
  color: var(--text-on-brand);
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.brand-mark {
  width: 44px;
  height: 44px;
  border-radius: var(--radius-md);
  display: grid;
  place-items: center;
  background: rgb(255 255 255 / 0.16);
  margin-bottom: var(--space-2);
}

.brand-title {
  margin: 0;
  font-size: var(--text-xl);
  font-weight: 650;
  letter-spacing: -0.01em;
}

.brand-sub {
  margin: 0;
  font-size: var(--text-sm);
  opacity: 0.85;
}

.brand-points {
  margin: var(--space-4) 0 0;
  padding-left: 18px;
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  font-size: var(--text-sm);
  line-height: 1.6;
  opacity: 0.92;
}

.brand-foot {
  margin: auto 0 0;
  font-size: var(--text-xs);
  opacity: 0.7;
}

/* ---- 右：表单 ---- */
.form-pane {
  padding: var(--space-8) var(--space-8) var(--space-6);
  display: flex;
  flex-direction: column;
}

.form-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: var(--space-5);
}

.form-head h2 {
  margin: 0;
  font-size: var(--text-lg);
  font-weight: 650;
  color: var(--text);
}

.submit {
  margin-top: var(--space-2);
}

.form-foot {
  margin-top: auto;
  padding-top: var(--space-5);
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: var(--space-2);
}

.foot-hint {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--text-faint);
  text-align: center;
}

/* ---- 窄屏：品牌区收成顶栏 ---- */
@media (max-width: 820px) {
  .login-card {
    grid-template-columns: 1fr;
  }
  .brand {
    padding: var(--space-6);
  }
  .brand-points,
  .brand-foot {
    display: none;
  }
}
</style>
