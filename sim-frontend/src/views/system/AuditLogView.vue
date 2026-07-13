<template>
  <div class="audit-log">
    <el-card shadow="never">
      <template #header>
        <div class="card-header">
          <span>审计日志</span>
          <div class="filters">
            <el-select v-model="filterModule" placeholder="模块" clearable style="width: 120px; margin-right: 8px">
              <el-option label="认证" value="auth" />
              <el-option label="设备" value="device" />
              <el-option label="下发" value="deploy" />
              <el-option label="监控" value="monitor" />
              <el-option label="AI" value="ai" />
              <el-option label="训练" value="training" />
            </el-select>
            <el-button @click="loadLogs">刷新</el-button>
          </div>
        </div>
      </template>
      <el-table :data="logs" v-loading="loading" stripe>
        <el-table-column prop="id" label="ID" width="70" />
        <el-table-column prop="username" label="用户" width="100" />
        <el-table-column prop="module" label="模块" width="80">
          <template #default="{ row }">
            <el-tag size="small">{{ row.module }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="action" label="操作" width="120" />
        <el-table-column prop="resource_type" label="资源类型" width="100" />
        <el-table-column prop="resource_id" label="资源ID" width="80" />
        <el-table-column prop="detail" label="详情" show-overflow-tooltip />
        <el-table-column prop="ip_address" label="IP地址" width="130" />
        <el-table-column prop="result" label="结果" width="80">
          <template #default="{ row }">
            <el-tag :type="row.result === 'success' ? 'success' : 'danger'" size="small">{{ row.result }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="时间" width="180">
          <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
        </el-table-column>
      </el-table>
      <el-pagination
        v-model:current-page="page"
        :page-size="20"
        :total="total"
        layout="total, prev, pager, next"
        style="margin-top: 16px; justify-content: flex-end"
        @current-change="loadLogs"
      />
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, watch } from 'vue'
import { ElMessage } from 'element-plus/es/components/message/index'
import { getAuditLogs } from '@/api/system'

interface AuditLog {
  id: number; user_id: number; username: string; module: string; action: string
  resource_type: string | null; resource_id: string | null; detail: string | null
  ip_address: string | null; result: string; created_at: string
}

const logs = ref<AuditLog[]>([])
const loading = ref(false)
const page = ref(1)
const total = ref(0)
const filterModule = ref('')

const formatTime = (iso: string) => iso ? new Date(iso).toLocaleString('zh-CN') : ''

const loadLogs = async () => {
  loading.value = true
  try {
    const params: Record<string, unknown> = { page: page.value, page_size: 20 }
    if (filterModule.value) params.module = filterModule.value
    const res = await getAuditLogs(params as Parameters<typeof getAuditLogs>[0]) as unknown as { items: AuditLog[]; total: number }
    logs.value = res.items
    total.value = res.total
  } catch {
    ElMessage.error('加载审计日志失败')
  } finally {
    loading.value = false
  }
}

watch(filterModule, () => { page.value = 1; loadLogs() })

onMounted(loadLogs)
</script>

<style scoped>
.card-header { display: flex; justify-content: space-between; align-items: center; }
.filters { display: flex; align-items: center; }
</style>
