import { createRouter, createWebHistory } from 'vue-router'

import AppLayout from '@/layouts/AppLayout.vue'
import AuthLayout from '@/layouts/AuthLayout.vue'
import { useAuthStore } from '@/stores/auth'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    {
      path: '/auth',
      component: AuthLayout,
      meta: { guestOnly: true },
      children: [
        { path: 'login', name: 'login', component: () => import('@/views/LoginView.vue') },
        { path: 'register', name: 'register', component: () => import('@/views/RegisterView.vue') },
      ],
    },
    {
      path: '/',
      component: AppLayout,
      meta: { requiresAuth: true },
      children: [
        { path: '', name: 'home', component: () => import('@/views/HomeView.vue') },
        { path: 'profile', name: 'profile', component: () => import('@/views/ProfileView.vue') },
        { path: 'pre-consultation', name: 'pre-consultation', component: () => import('@/views/PreConsultationView.vue') },
        { path: 'report-interpretation', name: 'report-interpretation', component: () => import('@/views/ReportInterpretationView.vue') },
        { path: 'hospitals', name: 'hospitals', component: () => import('@/views/HospitalSearchView.vue') },
        { path: 'hospitals/:id', name: 'hospital-detail', component: () => import('@/views/HospitalDetailView.vue') },
        { path: 'knowledge-base', name: 'knowledge-base', component: () => import('@/views/KnowledgeBaseAdminView.vue'), meta: { roles: ['hospital_admin', 'platform_admin'] } },
      ],
    },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  await auth.restoreSession()
  if (to.meta.requiresAuth && !auth.isAuthenticated) return { name: 'login', query: { redirect: to.fullPath } }
  if (to.meta.guestOnly && auth.isAuthenticated) return { name: 'home' }
  const roles = to.meta.roles as string[] | undefined
  if (roles && (!auth.user || !roles.includes(auth.user.role))) return { name: 'home' }
})

export default router
