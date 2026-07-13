import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  { path: '/login', name: 'Login', component: () => import('../views/LoginView.vue') },
  {
    path: '/',
    component: () => import('../views/LayoutView.vue'),
    redirect: '/dashboard',
    children: [
      { path: 'dashboard', name: '运维总览', component: () => import('../views/dashboard/DashboardView.vue') },
      { path: 'devices', name: '设备管理', component: () => import('../views/device/DeviceListView.vue') },
      { path: 'topology', name: '拓扑可视化', component: () => import('../views/device/TopologyView.vue') },
      { path: 'webssh/:deviceId?', name: 'WebSSH终端', component: () => import('../views/device/WebSSHView.vue') },
      { path: 'ai', name: 'AI助手', component: () => import('../views/ai/AIAssistantView.vue') },
      { path: 'knowledge', name: '知识库管理', component: () => import('../views/ai/KnowledgeView.vue') },
      { path: 'deploy', name: '配置下发', component: () => import('../views/deploy/DeployCenterView.vue') },
      { path: 'config-versions', name: '配置版本', component: () => import('../views/deploy/ConfigVersionView.vue') },
      { path: 'monitor', name: '监控大盘', component: () => import('../views/monitor/MonitorDashboardView.vue') },
      { path: 'alarms', name: '告警管理', component: () => import('../views/monitor/AlarmView.vue') },
      { path: 'training', name: '实训考核', component: () => import('../views/training/TrainingLabView.vue') },
      { path: 'system/info', name: '系统信息', component: () => import('../views/system/SystemInfoView.vue') },
      { path: 'system/config', name: '系统配置', component: () => import('../views/system/SystemConfigView.vue') },
      { path: 'system/audit', name: '审计日志', component: () => import('../views/system/AuditLogView.vue') },
      { path: 'system/tasks', name: '后台任务', component: () => import('../views/system/BackgroundTaskView.vue') },
      { path: 'system/logs', name: '日志文件', component: () => import('../views/system/LogFileView.vue') },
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
