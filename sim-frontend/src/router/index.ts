import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  { path: '/login', name: 'Login', component: () => import('../views/LoginView.vue') },
  {
    path: '/',
    component: () => import('../views/LayoutView.vue'),
    redirect: '/devices',
    children: [
      { path: 'devices', name: 'Devices', component: () => import('../views/device/DeviceListView.vue') },
      { path: 'topology', name: 'Topology', component: () => import('../views/device/TopologyView.vue') },
      { path: 'webssh/:deviceId?', name: 'WebSSH', component: () => import('../views/device/WebSSHView.vue') },
    ]
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

// 路由守卫
router.beforeEach((to, from, next) => {
  const token = localStorage.getItem('token')
  if (to.path !== '/login' && !token) {
    next('/login')
  } else {
    next()
  }
})

export default router
