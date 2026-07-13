<template>
  <div class="background-task">
    <el-card shadow="never">
      <template #header>
        <div class="card-header">
          <span>后台任务</span>
          <div class="filters">
            <el-select v-model="filterStatus" placeholder="状态" clearable style="width: 120px; margin-right: 8px">
              <el-option label="等待中" value="pending" />
              <el-option label="运行中" value="running" />
              <el-option label="成功" value="success" />
              <el-option label="失败" value="failed" />
              <el-option label="已取消" value="cancelled" />
            </el-select>
            <el-button @click="loadTasks">刷新</el-button>
          </div>
        </div>
      </template>
      <el-table :data="tasks" v-loading="loading" stripe>
        <el-table-column prop="id" label="ID" width="70" />
        <el-table-column prop="task_name" label="任务名称" width="200" />
        <el-table-column prop="task_type" label="类型" width="100">
          <template #default="{ row }">
            <el-tag size="small">{{ row.task_type }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="statusType(row.status)" size="small">{{ statusLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="进度" width="120">
          <template #default="{ row }">
            <el-progress :percentage="row.progress" :status="row.status === 'failed' ? 'exception' : row.status === 'success' ? 'success' : undefined" :stroke-width="10" />
          </template>
        </el-table-column>
        <el-table-column prop="error_message" label="错误信息" show-overflow-tooltip />
        <el-table-column prop="created_at" label="创建时间" width="180">
          <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, watch } from 'vue'
import { ElMessage } from 'element-plus/es/components/message/index'
import { listBackgroundTasks } from '@/api/system'

interface TaskItem {
  id: number; task_type: string; task_name: string; status: string
  progress: number; result: string | null; error_message: string | null
  created_at: string
}

const tasks = ref<TaskItem[]>([])
const loading = ref(false)
const filterStatus = ref('')

const formatTime = (iso: string) => iso ? new Date(iso).toLocaleString('zh-CN') : ''

const statusType = (s: string) => ({ pending: 'info', running: '', success: 'success', failed: 'danger', cancelled: 'warning' }[s] || 'info')
const statusLabel = (s: string) => ({ pending: '等待中', running: '运行中', success: '成功', failed: '失败', cancelled: '已取消' }[s] || s)

const loadTasks = async () => {
  loading.value = true
  try {
    const res = await listBackgroundTasks(filterStatus.value || undefined) as unknown as { items: TaskItem[] }
    tasks.value = res.items
  } catch {
    ElMessage.error('加载任务失败')
  } finally {
    loading.value = false
  }
}

watch(filterStatus, loadTasks)

onMounted(loadTasks)
</script>

<style scoped>
.card-header { display: flex; justify-content: space-between; align-items: center; }
.filters { display: flex; align-items: center; }
</style>
