import { createRouter, createWebHistory } from 'vue-router'
import { getToken, getRole } from '@/lib/api/client'
import { OPEN_STAGE } from '@/config'

const routes = [
  {
    path: '/login',
    name: 'Login',
    component: () => import('@/features/auth/LoginView.vue'),
    meta: { title: '登录' },
  },

  // ---- 旧路径兼容：全部重定向到新结构，防收藏夹失效 ----
  { path: '/smart-diagnosis', redirect: '/diagnosis' },
  { path: '/smart-diagnosis-v2', redirect: '/diagnosis' },
  { path: '/consultation-records', redirect: '/records' },
  { path: '/expert-diagnosis', redirect: '/expert' },
  { path: '/pathology-entry', redirect: '/pathology' },
  { path: '/knowledge-base', redirect: '/knowledge' },
  { path: '/prescription', redirect: '/prescriptions' },

  {
    path: '/',
    component: () => import('@/features/shell/AppShell.vue'),
    redirect: '/diagnosis',
    meta: { requiresAuth: true },
    children: [
      {
        path: 'diagnosis',
        name: 'Diagnosis',
        component: () => import('@/features/diagnosis/DiagnosisView.vue'),
        meta: { title: '智能诊断' },
      },
      {
        path: 'records',
        name: 'Records',
        component: () => import('@/features/records/RecordsView.vue'),
        meta: { title: '问诊记录' },
      },
      {
        path: 'expert',
        name: 'Expert',
        component: () => import('@/features/expert/ExpertView.vue'),
        meta: { title: '专家工作台', requiresExpert: true },
      },
      {
        path: 'pathology',
        name: 'Pathology',
        component: () => import('@/features/pathology/PathologyView.vue'),
        meta: { title: '病理检验录入' },
      },
      {
        path: 'knowledge',
        name: 'Knowledge',
        component: () => import('@/features/knowledge/KnowledgeView.vue'),
        meta: { title: '知识库管理', requiresExpert: true },
      },
      {
        path: 'prescriptions',
        name: 'Prescriptions',
        component: () => import('@/features/prescription/PrescriptionView.vue'),
        meta: { title: '处方管理', requiresExpert: true },
      },
    ],
  },
]

const router = createRouter({ history: createWebHistory(), routes })

router.beforeEach((to) => {
  const token = getToken()
  if (to.meta.requiresAuth && !token) {
    return { path: '/login', query: { redirect: to.fullPath } }
  }
  if (to.path === '/login' && token) {
    return { path: '/' }
  }
  // 专家页门禁：OPEN_STAGE 为真时只要求登录（测试期放开）
  if (to.meta.requiresExpert && !OPEN_STAGE) {
    const role = getRole()
    if (role !== 'expert' && role !== 'admin') {
      return { path: '/diagnosis' }
    }
  }
  return true
})

export default router
