import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  { path: '/login', name: 'Login', component: () => import('../views/LoginView.vue') },
  {
    path: '/',
    component: () => import('../views/LayoutView.vue'),
    redirect: '/devices',
    children: [
      { path: 'devices', name: '设备管理', component: () => import('../views/device/DeviceListView.vue') },
      { path: 'topology', name: '拓扑可视化', component: () => import('../views/device/TopologyView.vue') },
      { path: 'webssh/:deviceId?', name: 'WebSSH终端', component: () => import('../views/device/WebSSHView.vue') },
      { path: 'ai', name: 'AI助手', component: () => import('../views/ai/AIAssistantView.vue') },
    ]
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

router.beforeEach((to, from, next) => {
  const token = localStorage.getItem('token')
  if (to.path !== '/login' && !token) {
    next('/login')
  } else {
    next()
  }
})

export default router
