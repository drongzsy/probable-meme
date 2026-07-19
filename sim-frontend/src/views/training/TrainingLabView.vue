<template>
  <div class="training-lab">
    <!-- 顶部统计 -->
    <el-row :gutter="16" style="margin-bottom: 16px">
      <el-col :span="6">
        <el-card shadow="hover">
          <div class="stat-card">
            <div class="stat-value">{{ stats.totalLabs }}</div>
            <div class="stat-label">Lab总数</div>
          </div>
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card shadow="hover">
          <div class="stat-card">
            <div class="stat-value" style="color: #67c23a">{{ stats.readyLabs }}</div>
            <div class="stat-label">就绪Lab</div>
          </div>
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card shadow="hover">
          <div class="stat-card">
            <div class="stat-value" style="color: #409eff">{{ stats.activeSessions }}</div>
            <div class="stat-label">进行中会话</div>
          </div>
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card shadow="hover">
          <div class="stat-card">
            <div class="stat-value" style="color: #e6a23c">{{ stats.passRate }}%</div>
            <div class="stat-label">通过率</div>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <!-- 操作栏 -->
    <el-card style="margin-bottom: 16px">
      <div style="display: flex; justify-content: space-between; align-items: center">
        <div style="display: flex; gap: 12px; align-items: center">
          <el-button type="primary" @click="showCreateDialog = true">创建Lab</el-button>
          <el-button @click="loadLabs">刷新</el-button>
        </div>
        <el-input v-model="searchText" placeholder="搜索Lab..." style="width: 240px" clearable />
      </div>
    </el-card>

    <!-- Lab列表 -->
    <el-card>
      <el-table :data="filteredLabs" v-loading="loading" stripe>
        <el-table-column prop="id" label="ID" width="70" />
        <el-table-column prop="title" label="Lab名称" min-width="180" />
        <el-table-column label="状态" width="110">
          <template #default="{ row }">
            <el-tag :type="statusType(row.status)">{{ statusLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="模式" width="90">
          <template #default="{ row }">
            <el-tag v-if="row.is_sandbox" type="warning" size="small">沙箱</el-tag>
            <el-tag v-else type="info" size="small">考核</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="time_limit_minutes" label="时限(分)" width="100" />
        <el-table-column label="创建时间" width="180">
          <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="280" fixed="right">
          <template #default="{ row }">
            <el-button-group>
              <el-button size="small" type="primary" @click="handleStart(row)">开始实训</el-button>
              <el-button size="small" type="warning" @click="handleSandbox(row)">沙箱模式</el-button>
              <el-button size="small" type="danger" @click="handleDelete(row)">删除</el-button>
            </el-button-group>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- 创建Lab对话框 -->
    <el-dialog v-model="showCreateDialog" title="创建实训Lab" width="560px">
      <el-form :model="createForm" label-width="100px">
        <el-form-item label="Lab名称">
          <el-input v-model="createForm.title" placeholder="输入Lab名称" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="createForm.description" type="textarea" :rows="3" placeholder="Lab描述" />
        </el-form-item>
        <el-form-item label="拓扑ID">
          <el-input-number v-model="createForm.topology_id" :min="1" />
        </el-form-item>
        <el-form-item label="时限(分钟)">
          <el-input-number v-model="createForm.time_limit_minutes" :min="5" :max="480" />
        </el-form-item>
        <el-form-item label="模式">
          <el-switch v-model="createForm.is_sandbox" active-text="沙箱" inactive-text="考核" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showCreateDialog = false">取消</el-button>
        <el-button type="primary" @click="submitCreate" :loading="submitting">确定</el-button>
      </template>
    </el-dialog>

    <!-- 会话详情对话框 -->
    <el-dialog v-model="showSessionDialog" title="实训会话" width="720px">
      <div v-if="currentSession">
        <el-descriptions :column="2" border>
          <el-descriptions-item label="会话ID">{{ currentSession.id }}</el-descriptions-item>
          <el-descriptions-item label="状态">
            <el-tag :type="sessionStatusType(currentSession.status)">{{ currentSession.status }}</el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="分数">{{ currentSession.score ?? '未评分' }}</el-descriptions-item>
          <el-descriptions-item label="通过">
            <el-tag v-if="currentSession.passed === true" type="success">通过</el-tag>
            <el-tag v-else-if="currentSession.passed === false" type="danger">未通过</el-tag>
            <span v-else>-</span>
          </el-descriptions-item>
          <el-descriptions-item label="用时">{{ formatDuration(currentSession.time_spent_seconds) }}</el-descriptions-item>
        </el-descriptions>

        <!-- 评分详情 -->
        <div v-if="currentSession?.score_detail" style="margin-top: 16px">
          <h4>评分详情</h4>
          <el-progress :percentage="currentSession.score_detail.operation_score" :format="() => currentSession!.score_detail!.operation_score + '分'" status="success" style="margin-bottom: 8px">
            <span>操作规范 (60%)</span>
          </el-progress>
          <el-progress :percentage="currentSession.score_detail.fault_score" :format="() => currentSession!.score_detail!.fault_score + '分'" status="warning" style="margin-bottom: 8px">
            <span>故障排除 (30%)</span>
          </el-progress>
          <el-progress :percentage="currentSession.score_detail.time_score" :format="() => currentSession!.score_detail!.time_score + '分'" status="primary">
            <span>用时效率 (10%)</span>
          </el-progress>
        </div>

        <!-- 操作日志 -->
        <div style="margin-top: 16px">
          <h4>操作日志</h4>
          <el-table :data="operationLogs" size="small" max-height="300">
            <el-table-column label="时间" width="170">
              <template #default="{ row }">{{ formatTime(row.timestamp) }}</template>
            </el-table-column>
            <el-table-column prop="action" label="操作" width="120" />
            <el-table-column prop="target_device" label="目标设备" width="140" />
            <el-table-column prop="command" label="命令" min-width="200" show-overflow-tooltip />
            <el-table-column label="结果" width="80">
              <template #default="{ row }">
                <el-tag :type="row.success ? 'success' : 'danger'" size="small">
                  {{ row.success ? '成功' : '失败' }}
                </el-tag>
              </template>
            </el-table-column>
          </el-table>
          <div style="margin-top: 8px">
            <el-button size="small" @click="handleExportJsonl">导出JSONL日志</el-button>
            <el-button size="small" type="primary" @click="handleLoadHint" :loading="hintLoading">获取训练提示</el-button>
            <el-button size="small" type="success" @click="handleLoadReport" :loading="reportLoading">生成复盘报告</el-button>
          </div>
        </div>

        <div v-if="trainingHint || trainingReport" style="margin-top: 16px">
          <el-divider content-position="left">训练辅助</el-divider>
          <el-alert v-if="trainingHint" :title="trainingHint.summary" type="info" :closable="false" style="margin-bottom: 12px">
            <template #default>
              <div>
                <div><strong>下一步</strong></div>
                <ul>
                  <li v-for="(item, index) in trainingHint.next_steps" :key="`next-${index}`">{{ item }}</li>
                </ul>
                <div><strong>纠错建议</strong></div>
                <ul>
                  <li v-for="(item, index) in trainingHint.corrections" :key="`fix-${index}`">{{ item }}</li>
                </ul>
              </div>
            </template>
          </el-alert>
          <el-card v-if="trainingReport" shadow="never">
            <template #header>
              <div style="display: flex; justify-content: space-between; align-items: center">
                <span>{{ trainingReport.title }}</span>
                <el-tag type="success">复盘报告</el-tag>
              </div>
            </template>
            <div style="white-space: pre-wrap; line-height: 1.7">{{ trainingReport.report_text }}</div>
          </el-card>
        </div>
      </div>
      <template #footer>
        <el-button @click="showSessionDialog = false">关闭</el-button>
        <el-button v-if="currentSession?.status === 'in_progress'" type="success" @click="handleScore">评分</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { ElMessage } from 'element-plus/es/components/message/index'
import { ElMessageBox } from 'element-plus/es/components/message-box/index'
import {
  listLabs, createLab, deleteLab, startSession, getSession,
  scoreSession, startSandbox, getOperationLogs, exportLogsJsonl,
  getTrainingHint, getTrainingReport,
} from '../../api/training'

interface Lab {
  id: number
  title: string
  description: string
  status: string
  topology_id: number
  objectives: string[]
  scoring_rules: Record<string, number>
  time_limit_minutes: number
  is_sandbox: boolean
  created_at: string
}

interface Session {
  id: number
  lab_id: number
  status: string
  score: number | null
  score_detail: Record<string, number> | null
  passed: boolean | null
  started_at: string | null
  completed_at: string | null
  time_spent_seconds: number | null
}

interface OpLog {
  id: number
  timestamp: string
  action: string
  target_device: string
  command: string
  result: string
  success: boolean
}

interface TrainingHint {
  session_id: number
  lab_id: number
  goal: string
  summary: string
  next_steps: string[]
  corrections: string[]
  explanations: string[]
  risk_notes: string[]
  coach_text: string
  sources: Record<string, unknown>[]
}

interface TrainingReport {
  session_id: number
  lab_id: number
  title: string
  summary: string
  key_findings: string[]
  root_causes: string[]
  impact_analysis: string[]
  recommendations: string[]
  timeline: Record<string, unknown>[]
  faults: Record<string, unknown>[]
  report_text: string
}

const loading = ref(false)
const submitting = ref(false)
const searchText = ref('')
const labs = ref<Lab[]>([])
const showCreateDialog = ref(false)
const showSessionDialog = ref(false)
const currentSession = ref<Session | null>(null)
const operationLogs = ref<OpLog[]>([])
const trainingHint = ref<TrainingHint | null>(null)
const trainingReport = ref<TrainingReport | null>(null)
const hintLoading = ref(false)
const reportLoading = ref(false)

const createForm = ref({
  title: '',
  description: '',
  topology_id: 1,
  time_limit_minutes: 60,
  is_sandbox: false,
})

const stats = computed(() => {
  const total = labs.value.length
  const ready = labs.value.filter(l => l.status === 'ready').length
  return { totalLabs: total, readyLabs: ready, activeSessions: 0, passRate: 0 }
})

const filteredLabs = computed(() => {
  if (!searchText.value) return labs.value
  const q = searchText.value.toLowerCase()
  return labs.value.filter(l => l.title.toLowerCase().includes(q))
})

function statusType(s: string) {
  const map: Record<string, string> = { draft: 'info', ready: 'success', in_progress: 'warning', completed: '' }
  return (map[s] || 'info') as '' | 'success' | 'warning' | 'info' | 'danger'
}

function statusLabel(s: string) {
  const map: Record<string, string> = { draft: '草稿', ready: '就绪', in_progress: '进行中', completed: '已完成' }
  return map[s] || s
}

function sessionStatusType(s: string) {
  const map: Record<string, string> = { pending: 'info', in_progress: 'warning', completed: 'success' }
  return (map[s] || 'info') as '' | 'success' | 'warning' | 'info' | 'danger'
}

function formatTime(t: string | null) {
  if (!t) return '-'
  return new Date(t).toLocaleString('zh-CN')
}

function formatDuration(sec: number | null) {
  if (!sec) return '-'
  const m = Math.floor(sec / 60)
  const s = sec % 60
  return `${m}分${s}秒`
}

async function loadLabs() {
  loading.value = true
  try {
    labs.value = await listLabs() as unknown as Lab[]
  } catch {
    ElMessage.error('加载Lab列表失败')
  } finally {
    loading.value = false
  }
}

async function submitCreate() {
  if (!createForm.value.title) {
    ElMessage.warning('请输入Lab名称')
    return
  }
  submitting.value = true
  try {
    await createLab(createForm.value)
    ElMessage.success('创建成功')
    showCreateDialog.value = false
    createForm.value = { title: '', description: '', topology_id: 1, time_limit_minutes: 60, is_sandbox: false }
    await loadLabs()
  } catch {
    ElMessage.error('创建失败')
  } finally {
    submitting.value = false
  }
}

async function handleStart(lab: Lab) {
  try {
    await ElMessageBox.confirm(`确认开始 "${lab.title}" 实训?`, '确认')
    const res = await startSession(lab.id) as unknown as { id: number }
    ElMessage.success('实训已开始')
    await loadSession(res.id)
  } catch { /* cancelled */ }
}

async function handleSandbox(lab: Lab) {
  try {
    const res = await startSandbox(lab.id) as unknown as { id: number }
    ElMessage.success('沙箱模式已启动')
    await loadSession(res.id)
  } catch {
    ElMessage.error('启动沙箱失败')
  }
}

async function handleDelete(lab: Lab) {
  try {
    await ElMessageBox.confirm(`确认删除 "${lab.title}"?`, '危险操作', { type: 'warning' })
    await deleteLab(lab.id)
    ElMessage.success('已删除')
    await loadLabs()
  } catch { /* cancelled */ }
}

async function loadSession(id: number) {
  try {
    currentSession.value = await getSession(id) as unknown as Session
    operationLogs.value = (await getOperationLogs(id)) as unknown as OpLog[]
    trainingHint.value = null
    trainingReport.value = null
    showSessionDialog.value = true
  } catch {
    ElMessage.error('加载会话失败')
  }
}

async function handleScore() {
  if (!currentSession.value) return
  try {
    const res = await scoreSession(currentSession.value.id) as unknown as Session
    currentSession.value = { ...currentSession.value, ...res }
    ElMessage.success('评分完成')
  } catch {
    ElMessage.error('评分失败')
  }
}

async function handleExportJsonl() {
  if (!currentSession.value) return
  try {
    const text = await exportLogsJsonl(currentSession.value.id) as unknown as string
    const blob = new Blob([text], { type: 'application/jsonl' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `session_${currentSession.value.id}_logs.jsonl`
    a.click()
    URL.revokeObjectURL(url)
  } catch {
    ElMessage.error('导出失败')
  }
}

async function handleLoadHint() {
  if (!currentSession.value) return
  hintLoading.value = true
  try {
    trainingHint.value = await getTrainingHint(currentSession.value.id) as unknown as TrainingHint
    ElMessage.success('训练提示已生成')
  } catch {
    ElMessage.error('获取训练提示失败')
  } finally {
    hintLoading.value = false
  }
}

async function handleLoadReport() {
  if (!currentSession.value) return
  reportLoading.value = true
  try {
    trainingReport.value = await getTrainingReport(currentSession.value.id) as unknown as TrainingReport
    ElMessage.success('复盘报告已生成')
  } catch {
    ElMessage.error('生成复盘报告失败')
  } finally {
    reportLoading.value = false
  }
}

onMounted(loadLabs)
</script>

<style scoped>
.training-lab {
  padding: 16px;
}
.stat-card {
  text-align: center;
}
.stat-value {
  font-size: 28px;
  font-weight: bold;
  color: #303133;
}
.stat-label {
  font-size: 13px;
  color: #909399;
  margin-top: 4px;
}
h4 {
  margin: 0 0 8px;
  color: #303133;
  font-size: 14px;
}
</style>
