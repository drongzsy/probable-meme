<template>
  <el-container class="app-layout">
    <el-aside width="210px" class="app-aside" :class="{ open: navOpen }">
      <div class="logo"><span class="logo-mark">IP</span><span>仿真运维工作台<small>Operations Center</small></span></div>
      <el-menu :default-active="route.path" router background-color="#0d151e" text-color="#91a4b5" active-text-color="#35c7d7" @select="navOpen = false">
        <el-menu-item-group title="工作台">
          <el-menu-item index="/dashboard"><span>运维总览</span></el-menu-item>
          <el-menu-item index="/topology"><span>拓扑可视化</span></el-menu-item>
        </el-menu-item-group>
        <el-menu-item-group title="设备与变更">
          <el-menu-item index="/devices"><span>设备管理</span></el-menu-item>
          <el-menu-item index="/webssh"><span>WebSSH终端</span></el-menu-item>
          <el-menu-item index="/deploy"><span>配置下发</span></el-menu-item>
          <el-menu-item index="/config-versions"><span>配置管理</span></el-menu-item>
        </el-menu-item-group>
        <el-menu-item-group title="监控与智能">
          <el-menu-item index="/monitor"><span>监控大盘</span></el-menu-item>
          <el-menu-item index="/alarms"><span>告警管理</span></el-menu-item>
          <el-menu-item index="/ai"><span>AI助手</span></el-menu-item>
          <el-menu-item index="/knowledge"><span>知识库管理</span></el-menu-item>
          <el-menu-item index="/training"><span>实训中心</span></el-menu-item>
        </el-menu-item-group>
        <el-sub-menu index="system">
          <template #title><span>系统管理</span></template>
          <el-menu-item index="/system/info">系统信息</el-menu-item>
          <el-menu-item index="/system/config">系统配置</el-menu-item>
          <el-menu-item index="/system/audit">审计日志</el-menu-item>
          <el-menu-item index="/system/tasks">后台任务</el-menu-item>
          <el-menu-item index="/system/logs">日志文件</el-menu-item>
        </el-sub-menu>
      </el-menu>
    </el-aside>
    <button v-if="navOpen" class="nav-scrim" aria-label="关闭导航" @click="navOpen = false"></button>
    <el-container>
      <el-header class="app-header">
        <div class="header-title"><button class="mobile-nav-toggle" title="打开导航" @click="navOpen = true">☰</button><span class="page-title">{{ route.name }}</span></div>
        <el-dropdown @command="handleCommand">
          <span class="user-trigger"><i></i>{{ user?.username || '用户' }}</span>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="logout">退出登录</el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </el-header>
      <el-main class="app-main"><router-view /></el-main>
    </el-container>
  </el-container>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
const route = useRoute()
const router = useRouter()
const navOpen = ref(false)
const user = computed(() => { try { return JSON.parse(localStorage.getItem('user') || '{}') } catch { return {} } })
const handleCommand = (cmd: string) => { if (cmd === 'logout') { localStorage.removeItem('token'); localStorage.removeItem('user'); router.push('/login') } }
</script>

<style scoped>
.app-layout { height: 100vh; background: #0b1118; }
.app-aside { background: #0d151e; border-right: 1px solid #263444; }
.logo { height: 64px; display: flex; align-items: center; gap: 10px; padding: 0 16px; color: #edf5fa; font-size: 14px; font-weight: 700; border-bottom: 1px solid #263444; }
.logo-mark { display: grid; place-items: center; width: 34px; height: 34px; border: 1px solid #35c7d7; color: #35c7d7; font-size: 12px; }
.logo small { display: block; margin-top: 2px; color: #657a8c; font-size: 9px; font-weight: 500; }
.app-header { display: flex; align-items: center; justify-content: space-between; height: 50px; border-bottom: 1px solid #263444; background: #0d151e; color: #dce8f2; }
.header-title { display: flex; align-items: center; gap: 10px; }
.mobile-nav-toggle { display: none; width: 32px; height: 32px; border: 1px solid #314459; background: transparent; color: #a8bac8; cursor: pointer; }
.nav-scrim { display: none; }
.page-title { font-size: 13px; font-weight: 600; }
.user-trigger { display: flex; align-items: center; gap: 8px; color: #a8bac8; font-size: 12px; cursor: pointer; }
.user-trigger i { width: 7px; height: 7px; border-radius: 50%; background: #55d98c; }
.app-main { padding: 16px 18px 22px; overflow: auto; background: #0b1118; }
:deep(.el-menu) { border-right: 0; }
:deep(.el-menu-item), :deep(.el-sub-menu__title) { height: 44px; line-height: 44px; font-size: 12px; }
:deep(.el-menu-item-group__title) { padding: 16px 16px 4px !important; color: #5f7487; font-size: 10px; letter-spacing: .08em; }
:deep(.el-menu-item.is-active) { border-left: 2px solid #35c7d7; background: #122330 !important; }
:deep(.el-menu-item:hover), :deep(.el-sub-menu__title:hover) { background: #111e29 !important; }
@media (max-width: 760px) {
  .app-aside { position: fixed; inset: 0 auto 0 0; z-index: 30; width: 210px !important; transform: translateX(-100%); transition: transform .2s ease; }
  .app-aside.open { transform: translateX(0); }
  .nav-scrim { position: fixed; inset: 0; z-index: 20; display: block; border: 0; background: rgba(0,0,0,.55); }
  .mobile-nav-toggle { display: inline-grid; place-items: center; }
  .app-main { padding: 10px; }
}
</style>
