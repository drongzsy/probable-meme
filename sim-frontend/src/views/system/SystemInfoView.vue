<template>
  <div class="system-info">
    <el-row :gutter="16">
      <el-col :span="12">
        <el-card shadow="never">
          <template #header><span>系统概览</span></template>
          <el-descriptions :column="1" border>
            <el-descriptions-item label="应用名称">{{ info.app_name }}</el-descriptions-item>
            <el-descriptions-item label="版本">{{ info.app_version }}</el-descriptions-item>
            <el-descriptions-item label="Python版本">{{ info.python_version }}</el-descriptions-item>
            <el-descriptions-item label="运行时间">{{ formatUptime(info.uptime_seconds as number) }}</el-descriptions-item>
            <el-descriptions-item label="日志级别">{{ info.log_level }}</el-descriptions-item>
          </el-descriptions>
        </el-card>
      </el-col>
      <el-col :span="12">
        <el-card shadow="never">
          <template #header><span>组件状态</span></template>
          <el-descriptions :column="1" border>
            <el-descriptions-item label="数据库">
              <el-tag :type="info.database_status === 'healthy' ? 'success' : 'danger'" size="small">{{ info.database_status }}</el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="LLM">
              <el-tag :type="info.llm_status === 'healthy' ? 'success' : info.llm_status === 'unavailable' ? 'warning' : 'danger'" size="small">{{ info.llm_status }}</el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="LLM提供商">{{ info.llm_provider }}</el-descriptions-item>
            <el-descriptions-item label="LLM模型">{{ info.llm_model }}</el-descriptions-item>
            <el-descriptions-item label="Fernet加密">
              <el-tag :type="info.fernet_configured ? 'success' : 'warning'" size="small">{{ info.fernet_configured ? '已配置' : '未配置' }}</el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="JWT密钥">
              <el-tag :type="info.jwt_configured ? 'success' : 'danger'" size="small">{{ info.jwt_configured ? '已配置' : '未配置' }}</el-tag>
            </el-descriptions-item>
          </el-descriptions>
        </el-card>
      </el-col>
    </el-row>
    <el-row :gutter="16" style="margin-top: 16px">
      <el-col :span="12">
        <el-card shadow="never">
          <template #header><span>资源统计</span></template>
          <el-descriptions :column="1" border>
            <el-descriptions-item label="设备数量">{{ info.device_count }}</el-descriptions-item>
            <el-descriptions-item label="用户数量">{{ info.user_count }}</el-descriptions-item>
          </el-descriptions>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus/es/components/message/index'
import { getSystemInfo } from '@/api/system'

const info = ref<Record<string, unknown>>({
  app_name: '', app_version: '', python_version: '', uptime_seconds: 0,
  log_level: '', database_status: '', llm_status: '', llm_provider: '', llm_model: '',
  fernet_configured: false, jwt_configured: false, device_count: 0, user_count: 0,
})

const formatUptime = (seconds: number) => {
  if (!seconds) return '-'
  const h = Math.floor(seconds / 3600)
  const m = Math.floor((seconds % 3600) / 60)
  return h > 0 ? `${h}小时${m}分钟` : `${m}分钟`
}

onMounted(async () => {
  try {
    info.value = await getSystemInfo() as any
  } catch {
    ElMessage.error('获取系统信息失败')
  }
})
</script>
