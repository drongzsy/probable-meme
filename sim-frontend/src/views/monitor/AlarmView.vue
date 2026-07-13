<template>
  <div class="alarm-view">
    <el-card>
      <template #header>
        <div style="display: flex; justify-content: space-between; align-items: center">
          <span>告警管理</span>
          <div style="display: flex; gap: 16px">
            <el-select v-model="filterStatus" placeholder="告警状态" clearable style="width: 120px" @change="loadAlarms">
              <el-option label="未处理" value="fired" />
              <el-option label="已确认" value="acknowledged" />
              <el-option label="已解决" value="resolved" />
              <el-option label="已关闭" value="closed" />
            </el-select>
            <el-select v-model="filterDevice" placeholder="选择设备" clearable style="width: 200px" @change="loadAlarms">
              <el-option v-for="device in devices" :key="device.id" :label="device.hostname" :value="device.id" />
            </el-select>
            <el-button @click="loadAlarms">刷新</el-button>
          </div>
        </div>
      </template>

      <el-table :data="alarms" v-loading="loading" stripe>
        <el-table-column prop="id" label="ID" width="60" />
        <el-table-column prop="device_id" label="设备ID" width="80" />
        <el-table-column prop="alarm_type" label="告警类型" width="150" />
        <el-table-column prop="severity" label="严重程度" width="100">
          <template #default="{ row }">
            <el-tag :type="getSeverityType(row.severity)">{{ row.severity }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="message" label="告警信息" show-overflow-tooltip />
        <el-table-column prop="metric_value" label="指标值" width="100" />
        <el-table-column prop="threshold" label="阈值" width="80" />
        <el-table-column prop="status" label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="getStatusType(row.status)">{{ getStatusLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="fired_at" label="触发时间" width="180" />
        <el-table-column label="操作" width="200">
          <template #default="{ row }">
            <el-button v-if="row.status === 'fired'" type="warning" link @click="handleAcknowledge(row)">确认</el-button>
            <el-button v-if="['fired', 'acknowledged'].includes(row.status)" type="success" link @click="handleClose(row)">关闭</el-button>
            <el-button type="primary" link @click="handleViewDetail(row)">详情</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- 告警详情对话框 -->
    <el-dialog v-model="detailDialogVisible" title="告警详情" width="600px">
      <el-descriptions :column="2" border>
        <el-descriptions-item label="告警ID">{{ currentAlarm?.id }}</el-descriptions-item>
        <el-descriptions-item label="设备ID">{{ currentAlarm?.device_id }}</el-descriptions-item>
        <el-descriptions-item label="告警类型">{{ currentAlarm?.alarm_type }}</el-descriptions-item>
        <el-descriptions-item label="严重程度">
          <el-tag :type="getSeverityType(currentAlarm?.severity)">{{ currentAlarm?.severity }}</el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="状态">
          <el-tag :type="getStatusType(currentAlarm?.status)">{{ getStatusLabel(currentAlarm?.status) }}</el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="指标值">{{ currentAlarm?.metric_value }}</el-descriptions-item>
        <el-descriptions-item label="阈值">{{ currentAlarm?.threshold }}</el-descriptions-item>
        <el-descriptions-item label="触发时间">{{ currentAlarm?.fired_at }}</el-descriptions-item>
        <el-descriptions-item label="确认时间">{{ currentAlarm?.acknowledged_at || '-' }}</el-descriptions-item>
        <el-descriptions-item label="解决时间">{{ currentAlarm?.resolved_at || '-' }}</el-descriptions-item>
        <el-descriptions-item label="关闭时间">{{ currentAlarm?.closed_at || '-' }}</el-descriptions-item>
      </el-descriptions>
      <div style="margin-top: 16px">
        <h4>告警信息</h4>
        <p>{{ currentAlarm?.message }}</p>
      </div>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus/es/components/message/index'
import { ElMessageBox } from 'element-plus/es/components/message-box/index'
import request from '../../api/request'

const loading = ref(false)
const filterStatus = ref<string | null>(null)
const filterDevice = ref<number | null>(null)
const devices = ref<any[]>([])
const alarms = ref<any[]>([])

// 详情对话框
const detailDialogVisible = ref(false)
const currentAlarm = ref<any>(null)

// 加载设备列表
const loadDevices = async () => {
  try {
    const res: any = await request.get('/devices')
    devices.value = res || []
  } catch {
    devices.value = []
  }
}

// 加载告警列表
const loadAlarms = async () => {
  loading.value = true
  try {
    const params: any = {}
    if (filterStatus.value) params.status = filterStatus.value
    if (filterDevice.value) params.device_id = filterDevice.value
    const res: any = await request.get('/alarms', { params })
    alarms.value = res || []
  } catch {
    alarms.value = []
  } finally {
    loading.value = false
  }
}

// 确认告警
const handleAcknowledge = async (alarm: any) => {
  try {
    await ElMessageBox.confirm('确定要确认此告警吗？', '确认告警', { type: 'warning' })
    await request.put(`/alarms/${alarm.id}/acknowledge`)
    ElMessage.success('告警已确认')
    loadAlarms()
  } catch (error: any) {
    if (error !== 'cancel') {
      ElMessage.error('确认告警失败')
    }
  }
}

// 关闭告警
const handleClose = async (alarm: any) => {
  try {
    await ElMessageBox.confirm('确定要关闭此告警吗？', '关闭告警', { type: 'warning' })
    await request.put(`/alarms/${alarm.id}/close`)
    ElMessage.success('告警已关闭')
    loadAlarms()
  } catch (error: any) {
    if (error !== 'cancel') {
      ElMessage.error('关闭告警失败')
    }
  }
}

// 查看详情
const handleViewDetail = (alarm: any) => {
  currentAlarm.value = alarm
  detailDialogVisible.value = true
}

// 严重程度类型
const getSeverityType = (severity: string) => {
  const map: Record<string, string> = {
    'critical': 'danger',
    'major': 'warning',
    'minor': 'info',
    'warning': 'warning'
  }
  return map[severity] || 'info'
}

// 状态类型
const getStatusType = (status: string) => {
  const map: Record<string, string> = {
    'fired': 'danger',
    'acknowledged': 'warning',
    'resolved': 'success',
    'closed': 'info'
  }
  return map[status] || 'info'
}

// 状态标签
const getStatusLabel = (status: string) => {
  const map: Record<string, string> = {
    'fired': '未处理',
    'acknowledged': '已确认',
    'resolved': '已解决',
    'closed': '已关闭'
  }
  return map[status] || status
}

onMounted(() => {
  loadDevices()
  loadAlarms()
})
</script>

<style scoped>
.alarm-view { padding: 16px; }
</style>
