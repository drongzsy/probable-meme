<template>
  <div class="config-management">
    <el-card>
      <template #header><span>配置管理</span></template>
      <el-tabs v-model="activeTab" @tab-change="handleTabChange">
        <el-tab-pane label="配置快照" name="snapshots">
          <div class="toolbar">
            <el-button @click="openDeviceSelector">选择采集设备（{{ selectedDeviceIds.length }}）</el-button>
            <el-button @click="selectAllDevices">全量设备</el-button>
            <span v-if="selectedDeviceIds.length" class="selection-tip">已选 {{ selectedDeviceIds.length }} 台设备，确认后采集并保存其当前配置。</span>
            <el-button type="primary" :disabled="!selectedDeviceIds.length" :loading="capturing" @click="handleCapture">采集并保存配置</el-button>
            <el-button :disabled="!snapshotSelection.length" @click="handleExportSnapshots">导出已选快照</el-button>
          </div>
          <el-alert title="采集只执行 display current-configuration，不会下发任何配置。" type="info" :closable="false" show-icon />
          <el-table :data="versions" v-loading="loading" stripe class="table" @selection-change="snapshotSelection = $event">
            <el-table-column type="selection" width="48" />
            <el-table-column prop="version_number" label="版本" width="80" />
            <el-table-column label="设备" min-width="130"><template #default="{ row }">{{ deviceName(row.device_id) }}</template></el-table-column>
            <el-table-column prop="device_id" label="设备 ID" width="88" />
            <el-table-column prop="source" label="来源" width="130" />
            <el-table-column prop="change_description" label="说明" show-overflow-tooltip />
            <el-table-column prop="created_at" label="采集时间" width="180" />
            <el-table-column label="操作" width="150"><template #default="{ row }">
              <el-button type="primary" link @click="openSnapshot(row)">查看</el-button>
              <el-button type="success" link @click="exportSnapshot(row)">导出</el-button>
              <el-button type="warning" link @click="openCompare(row)">比对</el-button>
            </template></el-table-column>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="配置差异比对" name="compare">
          <div class="toolbar">
            <el-select v-model="compareVersion1" placeholder="选择快照 A" clearable><el-option v-for="v in versions" :key="v.id" :label="snapshotLabel(v)" :value="v.id" /></el-select>
            <el-select v-model="compareVersion2" placeholder="选择快照 B" clearable><el-option v-for="v in versions" :key="v.id" :label="snapshotLabel(v)" :value="v.id" /></el-select>
            <el-button type="primary" @click="compareSnapshots">比对快照</el-button>
            <el-button :disabled="!diffResult" @click="exportDiff">导出差异</el-button>
            <el-button type="primary" :disabled="!diffResult" :loading="analyzing" @click="analyzeDiff">AI 差异分析</el-button>
          </div>
          <el-card shadow="never" class="local-compare">
            <template #header>本地 A / B 配置文件比对（仅本次浏览器会话，不上传文件）</template>
            <input type="file" accept=".txt,.cfg,.conf" @change="readLocalFile($event, 'left')" />
            <input type="file" accept=".txt,.cfg,.conf" @change="readLocalFile($event, 'right')" />
            <el-button :disabled="!localLeft || !localRight" @click="compareLocalFiles">比对本地文件</el-button>
          </el-card>
          <pre v-if="diffResult" class="result">{{ JSON.stringify(diffResult.diff || diffResult, null, 2) }}</pre>
          <pre v-if="localDiff" class="result">{{ JSON.stringify(localDiff, null, 2) }}</pre>
          <pre v-if="aiReport" class="result">{{ aiReport.report_text }}</pre>
        </el-tab-pane>

        <el-tab-pane label="配置变更日志" name="logs">
          <div class="toolbar"><el-input v-model="logTaskId" placeholder="按任务项 ID 筛选" clearable style="width: 220px" /><el-button @click="loadLogs">查询</el-button></div>
          <el-table :data="logs" v-loading="logsLoading" stripe>
            <el-table-column prop="task_id" label="任务项" width="100" />
            <el-table-column prop="action" label="操作" width="160" />
            <el-table-column prop="result" label="结果" width="110" />
            <el-table-column prop="detail" label="摘要" show-overflow-tooltip />
            <el-table-column prop="created_at" label="时间" width="190" />
            <el-table-column label="操作" width="110"><template #default="{ row }"><el-button type="primary" link @click="openChangeDetail(row)">查看变更</el-button></template></el-table-column>
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </el-card>

    <el-dialog v-model="viewDialogVisible" title="配置快照" width="900px">
      <el-descriptions :column="2" border><el-descriptions-item label="版本">{{ currentVersion?.version_number }}</el-descriptions-item><el-descriptions-item label="设备 ID">{{ currentVersion?.device_id }}</el-descriptions-item><el-descriptions-item label="来源">{{ currentVersion?.source }}</el-descriptions-item><el-descriptions-item label="时间">{{ currentVersion?.created_at }}</el-descriptions-item></el-descriptions>
      <pre class="snapshot-content">{{ currentVersion?.config_snapshot }}</pre>
    </el-dialog>

    <el-dialog v-model="changeDialogVisible" title="配置变更详情" width="960px">
      <el-skeleton :loading="changeLoading" animated>
        <template #default>
          <el-descriptions :column="2" border>
            <el-descriptions-item label="任务项">{{ changeTask?.id }}</el-descriptions-item><el-descriptions-item label="设备">{{ deviceName(changeTask?.device_id) }}</el-descriptions-item>
            <el-descriptions-item label="状态">{{ changeTask?.status }}</el-descriptions-item><el-descriptions-item label="执行引擎">{{ changeTask?.engine }}</el-descriptions-item>
            <el-descriptions-item label="记录时间" :span="2">{{ changeLog?.created_at }}</el-descriptions-item>
          </el-descriptions>
          <h4>本次下发脚本</h4><pre class="snapshot-content">{{ changeTask?.config_content || '无' }}</pre>
          <template v-if="changeTask?.result_output"><h4>设备回读结果</h4><pre class="snapshot-content">{{ changeTask.result_output }}</pre></template>
          <template v-if="changeTask?.error_message"><h4>执行失败原因</h4><pre class="snapshot-content">{{ changeTask.error_message }}</pre></template>
          <template v-if="changeTask?.verify_diff"><h4>校验差异</h4><pre class="snapshot-content">{{ changeTask.verify_diff }}</pre></template>
          <template v-if="changeBeforeSnapshot && changeAfterSnapshot"><h4>配置快照差异</h4><pre class="snapshot-content">{{ JSON.stringify(changeDiff?.diff || changeDiff, null, 2) }}</pre></template>
          <el-alert v-else title="暂无该任务前后的两份配置快照，仅展示本次下发脚本与执行结果。" type="info" :closable="false" show-icon />
        </template>
      </el-skeleton>
    </el-dialog>

    <el-dialog v-model="deviceDialogVisible" title="选择需要保存配置的设备" width="860px">
      <el-alert title="仅采集所勾选设备的运行配置；采集过程不会下发配置。" type="info" :closable="false" show-icon />
      <div class="toolbar"><el-button @click="selectAllPending">全选</el-button><el-button @click="clearPending">取消全选</el-button></div>
      <el-table ref="deviceTableRef" :data="devices" row-key="id" max-height="420" @selection-change="updatePendingDevices">
        <el-table-column type="selection" reserve-selection width="55" />
        <el-table-column prop="hostname" label="设备名称" min-width="180" />
        <el-table-column prop="mgmt_ip" label="管理地址" min-width="160" />
        <el-table-column prop="status" label="状态" width="120" />
        <el-table-column prop="model" label="型号" min-width="140" />
      </el-table>
      <template #footer><el-button @click="deviceDialogVisible = false">取消</el-button><el-button type="primary" @click="confirmDevices">确定选择（{{ pendingDeviceIds.length }}）</el-button></template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { nextTick, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus/es/components/message/index'
import request from '../../api/request'
import { captureConfigVersions, compareVersions, getDeployChangeLogs, getDeployTask } from '../../api/deploy'
import { generateReport } from '../../api/ai'

const route = useRoute()
const activeTab = ref(String(route.query.tab || 'snapshots'))
const devices = ref<any[]>([])
const versions = ref<any[]>([])
const logs = ref<any[]>([])
const selectedDeviceIds = ref<number[]>([])
const pendingDeviceIds = ref<number[]>([])
const snapshotSelection = ref<any[]>([])
const loading = ref(false)
const logsLoading = ref(false)
const capturing = ref(false)
const logTaskId = ref(String(route.query.task_id || ''))
const viewDialogVisible = ref(false)
const currentVersion = ref<any>(null)
const compareVersion1 = ref<number | null>(null)
const compareVersion2 = ref<number | null>(null)
const diffResult = ref<any>(null)
const localLeft = ref('')
const localRight = ref('')
const localDiff = ref<any>(null)
const analyzing = ref(false)
const aiReport = ref<any>(null)
const deviceDialogVisible = ref(false)
const deviceTableRef = ref<any>(null)
const changeDialogVisible = ref(false)
const changeLoading = ref(false)
const changeLog = ref<any>(null)
const changeTask = ref<any>(null)
const changeBeforeSnapshot = ref<any>(null)
const changeAfterSnapshot = ref<any>(null)
const changeDiff = ref<any>(null)

const snapshotLabel = (v: any) => `设备 ${v.device_id} · V${v.version_number} · ${v.created_at}`
const deviceName = (deviceId: number) => devices.value.find(device => device.id === deviceId)?.hostname || `设备 ${deviceId}`
const downloadText = (filename: string, content: string) => { const link = document.createElement('a'); link.href = URL.createObjectURL(new Blob([content], { type: 'text/plain;charset=utf-8' })); link.download = filename; link.click(); URL.revokeObjectURL(link.href) }
const loadDevices = async () => { try { devices.value = (await request.get('/devices')) as any[] } catch { devices.value = [] } }
const loadVersions = async () => { loading.value = true; try { versions.value = (await request.get('/config-versions')) as any[] } catch { versions.value = []; ElMessage.error('加载配置快照失败') } finally { loading.value = false } }
const loadLogs = async () => { logsLoading.value = true; try { logs.value = (await getDeployChangeLogs(logTaskId.value ? { task_id: Number(logTaskId.value) } : undefined)) as any[] } catch { logs.value = []; ElMessage.error('加载配置变更日志失败') } finally { logsLoading.value = false } }
const openChangeDetail = async (log: any) => {
  changeDialogVisible.value = true; changeLoading.value = true; changeLog.value = log; changeTask.value = null; changeBeforeSnapshot.value = null; changeAfterSnapshot.value = null; changeDiff.value = null
  try {
    const task = await getDeployTask(Number(log.task_id)); changeTask.value = task
    const after = versions.value.find(version => version.deploy_task_id === task.id)
    const before = after && versions.value.filter(version => version.device_id === task.device_id && version.id !== after.id && new Date(version.created_at) <= new Date(after.created_at)).sort((left, right) => +new Date(right.created_at) - +new Date(left.created_at))[0]
    changeBeforeSnapshot.value = before || null; changeAfterSnapshot.value = after || null
    if (before && after) changeDiff.value = await compareVersions(before.id, after.id)
  } catch { ElMessage.error('加载配置变更详情失败') } finally { changeLoading.value = false }
}
const openDeviceSelector = async () => { pendingDeviceIds.value = [...selectedDeviceIds.value]; deviceDialogVisible.value = true; await nextTick(); devices.value.forEach(device => deviceTableRef.value?.toggleRowSelection(device, pendingDeviceIds.value.includes(device.id))) }
const updatePendingDevices = (selected: any[]) => { pendingDeviceIds.value = selected.map(device => device.id) }
const selectAllPending = () => devices.value.forEach(device => deviceTableRef.value?.toggleRowSelection(device, true))
const clearPending = () => deviceTableRef.value?.clearSelection()
const confirmDevices = () => { selectedDeviceIds.value = [...pendingDeviceIds.value]; deviceDialogVisible.value = false }
const selectAllDevices = () => { selectedDeviceIds.value = devices.value.map(device => device.id); ElMessage.success(`已选择全部 ${selectedDeviceIds.value.length} 台设备`) }
const handleCapture = async () => { capturing.value = true; try { const result: any[] = await captureConfigVersions(selectedDeviceIds.value); ElMessage.success(`已保存 ${result.length} 个配置快照`); await loadVersions() } catch (error: any) { ElMessage.error(error.response?.data?.detail || '配置采集失败') } finally { capturing.value = false } }
const openSnapshot = (version: any) => { currentVersion.value = version; viewDialogVisible.value = true }
const exportSnapshot = (version: any) => downloadText(`config-snapshot-${version.device_id}-v${version.version_number}.txt`, version.config_snapshot)
const handleExportSnapshots = () => snapshotSelection.value.forEach(exportSnapshot)
const openCompare = (version: any) => { activeTab.value = 'compare'; compareVersion1.value = version.id; compareVersion2.value = null; diffResult.value = null }
const compareSnapshots = async () => { if (!compareVersion1.value || !compareVersion2.value) return ElMessage.warning('请选择两个快照'); try { diffResult.value = await request.get('/config-versions/compare', { params: { version1: compareVersion1.value, version2: compareVersion2.value } }); aiReport.value = null } catch { ElMessage.error('配置快照比对失败') } }
const exportDiff = () => downloadText('config-diff.json', JSON.stringify(diffResult.value?.diff || diffResult.value, null, 2))
const analyzeDiff = async () => { analyzing.value = true; try { aiReport.value = await generateReport({ title: '配置差异分析报告', source_text: JSON.stringify(diffResult.value?.diff || diffResult.value), context: `配置快照 ${compareVersion1.value} 与 ${compareVersion2.value} 的差异` }) } catch { ElMessage.error('AI 差异分析失败，原始差异仍可导出') } finally { analyzing.value = false } }
const readLocalFile = async (event: Event, side: 'left' | 'right') => { const file = (event.target as HTMLInputElement).files?.[0]; if (!file) return; if (side === 'left') localLeft.value = await file.text(); else localRight.value = await file.text() }
const compareLocalFiles = () => { const lines = (text: string) => new Set(text.split('\n').map(line => line.trim().replace(/\s+/g, ' ').toLowerCase()).filter(Boolean)); const left = lines(localLeft.value); const right = lines(localRight.value); localDiff.value = { added: [...right].filter(line => !left.has(line)), removed: [...left].filter(line => !right.has(line)), changed: [] } }
const handleTabChange = (tab: string | number) => { if (tab === 'logs') loadLogs() }
onMounted(async () => { await Promise.all([loadDevices(), loadVersions()]); if (activeTab.value === 'logs') loadLogs() })
</script>

<style scoped>
.config-management { padding: 16px; }
.toolbar { display: flex; align-items: center; flex-wrap: wrap; gap: 12px; margin-bottom: 16px; }
.selection-tip { color: #606266; }
.table { margin-top: 16px; }
.local-compare { margin: 16px 0; }
.local-compare input { margin-right: 12px; }
.result, .snapshot-content { margin-top: 16px; padding: 12px; background: #f5f5f5; border-radius: 4px; max-height: 420px; overflow: auto; white-space: pre-wrap; }
h4 { margin: 18px 0 8px; }
</style>
