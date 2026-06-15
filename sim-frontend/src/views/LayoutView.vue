<template>
  <el-container style="height: 100vh">
    <el-aside width="220px" style="background: #304156">
      <div class="logo">IP仿真工作台</div>
      <el-menu :default-active="route.path" router background-color="#304156" text-color="#bfcbd9" active-text-color="#409eff">
        <el-menu-item index="/devices"><span>设备管理</span></el-menu-item>
        <el-menu-item index="/topology"><span>拓扑可视化</span></el-menu-item>
        <el-menu-item index="/webssh"><span>WebSSH终端</span></el-menu-item>
        <el-menu-item index="/ai"><span>AI助手</span></el-menu-item>
        <el-menu-item index="/knowledge"><span>知识库管理</span></el-menu-item>
        <el-menu-item index="/deploy"><span>配置下发</span></el-menu-item>
        <el-menu-item index="/config-versions"><span>配置版本</span></el-menu-item>
        <el-menu-item index="/monitor"><span>监控大盘</span></el-menu-item>
        <el-menu-item index="/alarms"><span>告警管理</span></el-menu-item>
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
    <el-container>
      <el-header style="display: flex; align-items: center; justify-content: space-between; border-bottom: 1px solid #eee">
        <span style="font-size: 16px; font-weight: 500">{{ route.name }}</span>
        <el-dropdown @command="handleCommand">
          <span style="cursor: pointer">{{ user?.username || '用户' }}</span>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="logout">退出登录</el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </el-header>
      <el-main><router-view /></el-main>
    </el-container>
  </el-container>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
const route = useRoute()
const router = useRouter()
const user = computed(() => { try { return JSON.parse(localStorage.getItem('user') || '{}') } catch { return {} } })
const handleCommand = (cmd: string) => { if (cmd === 'logout') { localStorage.removeItem('token'); localStorage.removeItem('user'); router.push('/login') } }
</script>

<style scoped>
.logo { height: 60px; display: flex; align-items: center; justify-content: center; color: #fff; font-size: 16px; font-weight: bold; border-bottom: 1px solid rgba(255,255,255,0.1); }
</style>
