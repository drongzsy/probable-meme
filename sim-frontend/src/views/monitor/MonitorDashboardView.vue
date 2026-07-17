<template>
  <div class="monitor-dashboard">
    <!-- 顶部统计卡片 -->
    <el-row :gutter="16" style="margin-bottom: 16px">
      <el-col :span="6">
        <el-card shadow="hover">
          <div class="stat-card">
            <div class="stat-value">{{ stats.totalDevices }}</div>
            <div class="stat-label">设备总数</div>
          </div>
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card shadow="hover">
          <div class="stat-card">
            <div class="stat-value" style="color: #67c23a">{{ stats.onlineDevices }}</div>
            <div class="stat-label">在线设备</div>
          </div>
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card shadow="hover">
          <div class="stat-card">
            <div class="stat-value" style="color: #f56c6c">{{ stats.activeAlarms }}</div>
            <div class="stat-label">活跃告警</div>
          </div>
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card shadow="hover">
          <div class="stat-card">
            <div class="stat-value" style="color: #e6a23c">{{ stats.warningAlarms }}</div>
            <div class="stat-label">警告告警</div>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <!-- 设备选择和采集触发 -->
    <el-card style="margin-bottom: 16px">
      <div style="display: flex; justify-content: space-between; align-items: center">
        <div style="display: flex; gap: 16px; align-items: center">
          <span>选择拓扑:</span>
          <el-select v-model="selectedTopology" placeholder="选择拓扑" style="width: 200px">
            <el-option v-for="t in topologies" :key="t.id" :label="t.name" :value="t.id" />
          </el-select>
          <el-button type="primary" @click="handleCollect" :loading="collecting">触发采集</el-button>
          <el-button type="success" @click="handleInspection" :loading="inspecting">触发巡检</el-button>
        </div>
        <div>
          <el-button @click="refreshData">刷新数据</el-button>
        </div>
      </div>
    </el-card>

    <!-- 图表区域 -->
    <el-row :gutter="16" style="margin-bottom: 16px">
      <el-col :span="12">
        <el-card>
          <template #header>CPU使用率趋势</template>
          <div ref="cpuChart" style="height: 300px"></div>
        </el-card>
      </el-col>
      <el-col :span="12">
        <el-card>
          <template #header>内存使用率趋势</template>
          <div ref="memoryChart" style="height: 300px"></div>
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="16">
      <el-col :span="12">
        <el-card>
          <template #header>接口状态分布</template>
          <div ref="interfaceChart" style="height: 300px"></div>
        </el-card>
      </el-col>
      <el-col :span="12">
        <el-card>
          <template #header>OSPF邻居数量</template>
          <div ref="ospfChart" style="height: 300px"></div>
        </el-card>
      </el-col>
    </el-row>

    <!-- 最近告警 -->
    <el-card style="margin-top: 16px">
      <template #header>
        <div style="display: flex; justify-content: space-between; align-items: center">
          <span>最近告警</span>
          <el-button type="primary" link @click="$router.push('/alarms')">查看全部</el-button>
        </div>
      </template>
      <el-table :data="recentAlarms" stripe>
        <el-table-column prop="device_name" label="设备" width="140" />
        <el-table-column prop="device_id" label="设备ID" width="80" />
        <el-table-column prop="alarm_type" label="告警类型" width="150" />
        <el-table-column prop="severity" label="严重程度" width="100">
          <template #default="{ row }">
            <el-tag :type="getSeverityType(row.severity)">{{ row.severity }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="message" label="告警信息" show-overflow-tooltip />
        <el-table-column prop="status" label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="row.status === 'fired' ? 'danger' : 'success'">{{ row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="fired_at" label="触发时间" width="180" />
      </el-table>
    </el-card>

    <el-card style="margin-top: 16px">
      <template #header>
        <div style="display: flex; justify-content: space-between; align-items: center">
          <span>巡检任务</span>
          <span style="color: #909399">最近巡检与报告回看</span>
        </div>
      </template>
      <el-table :data="inspectionTasks" stripe>
        <el-table-column prop="id" label="任务ID" width="80" />
        <el-table-column prop="job_type" label="类型" width="100">
          <template #default="{ row }">
            <el-tag>{{ getTaskTypeLabel(row.job_type) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="getTaskStatusType(row.status)">{{ row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="success_count" label="成功" width="80" />
        <el-table-column prop="failure_count" label="失败" width="80" />
        <el-table-column prop="created_at" label="创建时间" width="180" />
        <el-table-column label="报告摘要">
          <template #default="{ row }">
            <span v-if="row.report">{{ row.report.alarm_count }} 条告警，{{ (row.report.metric_types || []).length }} 类指标</span>
            <span v-else>无</span>
          </template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted } from 'vue'
import { ElMessage } from 'element-plus/es/components/message/index'
import * as echarts from 'echarts'
import request from '../../api/request'
import { getMonitorStats, getMonitorTrends, getMonitorTasks, triggerCollection, runInspection } from '../../api/monitor'

const collecting = ref(false)
const inspecting = ref(false)
const selectedTopology = ref<number | null>(null)
const topologies = ref<any[]>([])
const recentAlarms = ref<any[]>([])
const inspectionTasks = ref<any[]>([])
const trendData = ref<any>({ metrics: {}, alarms: [], summary: {} })

// 统计数据
const stats = ref({
  totalDevices: 0,
  onlineDevices: 0,
  activeAlarms: 0,
  warningAlarms: 0
})

// 图表引用
const cpuChart = ref<HTMLElement>()
const memoryChart = ref<HTMLElement>()
const interfaceChart = ref<HTMLElement>()
const ospfChart = ref<HTMLElement>()

// 图表实例
let cpuChartInstance: echarts.ECharts | null = null
let memoryChartInstance: echarts.ECharts | null = null
let interfaceChartInstance: echarts.ECharts | null = null
let ospfChartInstance: echarts.ECharts | null = null

// SSE连接
let eventSource: EventSource | null = null

// 加载拓扑列表
const loadTopologies = async () => {
  try {
    const res: any = await request.get('/topologies')
    topologies.value = res || []
    if (!selectedTopology.value && topologies.value.length > 0) {
      selectedTopology.value = topologies.value[0].id
    }
  } catch {
    topologies.value = []
  }
}

// 加载统计数据
const loadStats = async () => {
  try {
    const res: any = await getMonitorStats()
    stats.value = res || stats.value
  } catch {
    // 使用默认值
  }
}

// 加载最近告警
const loadRecentAlarms = async () => {
  try {
    const res: any = await request.get('/alarms', { params: { limit: 10 } })
    recentAlarms.value = res || []
  } catch {
    recentAlarms.value = []
  }
}

const loadInspectionTasks = async () => {
  try {
    const params = selectedTopology.value ? { topology_id: selectedTopology.value, job_type: 'inspection', limit: 10 } : { job_type: 'inspection', limit: 10 }
    const res: any = await getMonitorTasks(params)
    inspectionTasks.value = res || []
  } catch {
    inspectionTasks.value = []
  }
}

// 触发采集
const handleCollect = async () => {
  if (!selectedTopology.value) {
    ElMessage.warning('请选择拓扑')
    return
  }
  collecting.value = true
  try {
    await triggerCollection(selectedTopology.value)
    ElMessage.success('采集任务已触发')
    setTimeout(refreshData, 2000)
  } catch (error: any) {
    ElMessage.error(error.response?.data?.detail || '采集失败')
  } finally {
    collecting.value = false
  }
}

const handleInspection = async () => {
  if (!selectedTopology.value) {
    ElMessage.warning('请选择拓扑')
    return
  }
  inspecting.value = true
  try {
    await runInspection(selectedTopology.value)
    ElMessage.success('巡检任务已触发')
    setTimeout(refreshData, 2000)
  } catch (error: any) {
    ElMessage.error(error.response?.data?.detail || '巡检失败')
  } finally {
    inspecting.value = false
  }
}

// 刷新数据
const refreshData = () => {
  loadStats()
  loadRecentAlarms()
  loadInspectionTasks()
  loadChartData()
}

// 加载图表数据
const loadChartData = async () => {
  try {
    const params = selectedTopology.value ? { topology_id: selectedTopology.value } : undefined
    const res: any = await getMonitorTrends(params)
    trendData.value = res || trendData.value
    updateCpuChart(trendData.value.metrics?.cpu_usage || [])
    updateMemoryChart(trendData.value.metrics?.memory_usage || [])
    updateInterfaceChart([
      { status: 'up', value: latestMetricValue(trendData.value.metrics?.interface_up || []) },
      { status: 'down', value: latestMetricValue(trendData.value.metrics?.interface_down || []) }
    ])
    updateOspfChart(trendData.value.metrics?.ospf_neighbor_count || [])
  } catch {
    updateCpuChart([])
    updateMemoryChart([])
    updateInterfaceChart([])
    updateOspfChart([])
  }
}

const latestMetricValue = (series: any[]) => {
  if (!series || series.length === 0) return 0
  return series[series.length - 1].value ?? 0
}

// 更新CPU图表
const updateCpuChart = (data: any[]) => {
  if (!cpuChartInstance) return
  cpuChartInstance.setOption({
    xAxis: { type: 'category', data: data.map(d => d.time) },
    yAxis: { type: 'value', max: 100 },
    series: [{ type: 'line', data: data.map(d => d.value), areaStyle: {} }],
    tooltip: { trigger: 'axis' }
  })
}

// 更新内存图表
const updateMemoryChart = (data: any[]) => {
  if (!memoryChartInstance) return
  memoryChartInstance.setOption({
    xAxis: { type: 'category', data: data.map(d => d.time) },
    yAxis: { type: 'value', max: 100 },
    series: [{ type: 'line', data: data.map(d => d.value), areaStyle: {} }],
    tooltip: { trigger: 'axis' }
  })
}

// 更新接口图表
const updateInterfaceChart = (data: any[]) => {
  if (!interfaceChartInstance) return
  interfaceChartInstance.setOption({
    series: [{
      type: 'pie',
      data: [
        { name: 'Up', value: data.filter(d => d.status === 'up').length },
        { name: 'Down', value: data.filter(d => d.status === 'down').length }
      ]
    }],
    tooltip: { trigger: 'item' }
  })
}

// 更新OSPF图表
const updateOspfChart = (data: any[]) => {
  if (!ospfChartInstance) return
  ospfChartInstance.setOption({
    xAxis: { type: 'category', data: data.map(d => d.time) },
    yAxis: { type: 'value' },
    series: [{ type: 'bar', data: data.map(d => d.value) }],
    tooltip: { trigger: 'axis' }
  })
}

const getTaskTypeLabel = (jobType: string) => ({ collection: '采集', inspection: '巡检' }[jobType] || jobType)
const getTaskStatusType = (status: string) => ({ success: 'success', failed: 'danger', running: 'warning', pending: 'info' }[status] || 'info')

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

// 初始化图表
const initCharts = () => {
  cpuChartInstance?.dispose()
  memoryChartInstance?.dispose()
  interfaceChartInstance?.dispose()
  ospfChartInstance?.dispose()

  if (cpuChart.value) {
    cpuChartInstance = echarts.init(cpuChart.value)
  }
  if (memoryChart.value) {
    memoryChartInstance = echarts.init(memoryChart.value)
  }
  if (interfaceChart.value) {
    interfaceChartInstance = echarts.init(interfaceChart.value)
  }
  if (ospfChart.value) {
    ospfChartInstance = echarts.init(ospfChart.value)
  }
}

// 连接SSE
const connectSSE = () => {
  eventSource = new EventSource('/api/v1/monitor/stream')
  eventSource.onmessage = (event) => {
    const data = JSON.parse(event.data)
    // 处理实时数据更新
    if (data.type === 'metric') {
      // 更新图表
    } else if (data.type === 'alarm') {
      // 更新告警列表
      loadRecentAlarms()
    }
  }
  eventSource.onerror = () => {
    console.error('SSE连接失败')
  }
}

onMounted(() => {
  initCharts()
  loadTopologies()
  refreshData()
  connectSSE()
})

onUnmounted(() => {
  cpuChartInstance?.dispose()
  memoryChartInstance?.dispose()
  interfaceChartInstance?.dispose()
  ospfChartInstance?.dispose()
  eventSource?.close()
})
</script>

<style scoped>
.monitor-dashboard { padding: 16px; }
.stat-card { text-align: center; }
.stat-value { font-size: 32px; font-weight: bold; color: #303133; }
.stat-label { font-size: 14px; color: #909399; margin-top: 8px; }
</style>
