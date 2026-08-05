<template>
  <div class="dashboard-shell">
    <div class="command-bar">
      <div>
        <div class="eyebrow">当前环境</div>
        <div class="environment-name">
          {{ summary?.environment_name || 'IP仿真运维管理工作台' }}
          <span class="status-dot" :class="summary?.environment_status || 'unknown'"></span>
        </div>
      </div>
      <div class="service-strip" v-if="summary">
        <div class="service-item">
          <span class="service-label">数据库</span>
          <strong :class="statusClass(summary.services.database.status)">{{ serviceLabel(summary.services.database.status) }}</strong>
        </div>
        <div class="service-item">
          <span class="service-label">SSH 可达</span>
          <strong :class="summary.devices.ssh_reachable === summary.devices.total ? 'ok-text' : 'warn-text'">{{ summary.devices.ssh_reachable }} / {{ summary.devices.total }}</strong>
        </div>
        <div class="service-item">
          <span class="service-label">模型</span>
          <strong :class="statusClass(summary.services.llm.status)">{{ summary.services.llm.model || serviceLabel(summary.services.llm.status) }}</strong>
        </div>
        <div class="service-item">
          <span class="service-label">知识库</span>
          <strong :class="statusClass(summary.services.knowledge.status)">{{ serviceLabel(summary.services.knowledge.status) }}</strong>
        </div>
        <div class="service-item clock">
          <span class="service-label">系统时间</span>
          <strong>{{ currentTime }}</strong>
        </div>
        <button class="icon-button" :disabled="loading" title="刷新总览" @click="loadSummary">↻</button>
      </div>
    </div>

    <div v-if="loading && !summary" class="state-panel">
      <span class="spinner"></span> 正在汇总运行状态
    </div>
    <el-alert v-else-if="error" :title="error" type="error" show-icon :closable="false">
      <template #default><el-button link type="primary" @click="loadSummary">重新加载</el-button></template>
    </el-alert>

    <template v-if="summary">
      <section class="kpi-grid" aria-label="运行状态摘要">
        <button class="kpi" @click="router.push('/devices')">
          <span>资产总数</span><strong>{{ summary.devices.total }}</strong><small>台设备</small>
        </button>
        <button class="kpi" @click="router.push('/devices')">
          <span>在线设备</span><strong class="ok-text">{{ summary.devices.online }}</strong><small>可达率 {{ onlineRate }}%</small>
        </button>
        <button class="kpi" @click="router.push('/topology')">
          <span>拓扑链路</span><strong>{{ summary.topology?.link_count || 0 }}</strong><small>{{ summary.topology?.name || '未配置主拓扑' }}</small>
        </button>
        <button class="kpi" @click="router.push('/deploy')">
          <span>运行任务</span><strong class="cyan-text">{{ summary.tasks.active }}</strong><small>{{ summary.tasks.pending }} 项等待</small>
        </button>
        <button class="kpi" @click="router.push('/deploy')">
          <span>待审批</span><strong class="warn-text">{{ summary.risks.pending_approval }}</strong><small>高风险变更</small>
        </button>
        <button class="kpi" @click="router.push('/alarms')">
          <span>活跃告警</span><strong class="danger-text">{{ summary.alarms.active }}</strong><small>{{ summary.alarms.critical }} 条严重</small>
        </button>
      </section>

      <div class="primary-grid">
        <div class="topology-column">
          <section class="panel topology-panel">
          <header class="panel-header">
            <div><span class="section-kicker">网络态势</span><h2>{{ summary.topology?.name || '基线拓扑' }}</h2></div>
            <div class="panel-actions">
              <span v-if="summary.topology" class="meta">{{ summary.topology.device_count }} 设备 · {{ summary.topology.link_count }} 链路</span>
              <el-button link type="primary" @click="router.push('/topology')">完整拓扑</el-button>
            </div>
          </header>
          <div v-if="!summary.topology?.nodes.length" class="empty-state">暂无主拓扑数据</div>
          <div v-else class="topology-canvas" @click="router.push('/topology')">
            <svg viewBox="0 0 1000 560" role="img" :aria-label="`${summary.topology.name}拓扑图`">
              <g class="topology-links">
                <line
                  v-for="link in topologyLinks"
                  :key="link.id"
                  :x1="link.x1" :y1="link.y1" :x2="link.x2" :y2="link.y2"
                  :class="{ down: link.status !== 'up' }"
                />
              </g>
              <g v-for="node in topologyNodes" :key="node.id" class="topology-node" :class="{ selected: selectedDevice?.id === node.id }" :transform="`translate(${node.x}, ${node.y})`" @click.stop="selectDevice(node)">
                <circle r="24" :class="node.status" />
                <text class="node-type" text-anchor="middle" y="4">{{ deviceMark(node.device_type) }}</text>
                <text class="node-name" text-anchor="middle" y="43">{{ node.hostname }}</text>
                <title>{{ node.hostname }} · {{ statusLabel(node.status) }} · {{ node.network_role }}</title>
              </g>
            </svg>
            <div class="topology-legend">
              <span><i class="legend-dot online"></i>在线</span>
              <span><i class="legend-dot offline"></i>离线</span>
              <span><i class="legend-dot unknown"></i>未知</span>
              <span><i class="legend-line"></i>链路</span>
            </div>
          </div>
          </section>

          <section v-if="selectedDevice" class="panel command-panel">
              <header class="panel-header">
                <div><span class="section-kicker">即时命令</span><h2>{{ selectedDevice.hostname }}</h2></div>
                <el-button link @click="closeDrawer">关闭</el-button>
              </header>
              <div class="device-meta">
                <span>{{ selectedDevice.mgmt_ip || '管理地址加载中' }}</span>
                <span :class="selectedDevice.status === 'online' ? 'ok-text' : 'warn-text'">{{ statusLabel(selectedDevice.status) }}</span>
                <span :class="sshReady ? 'ok-text' : 'muted-text'">SSH {{ sshReady ? '已就绪' : '连接中' }}</span>
              </div>
              <el-input v-model="commandText" type="textarea" :rows="6" placeholder="输入多行 VRP 命令；将直接发送至当前设备" />
              <div class="command-actions">
                <el-button :disabled="!commandText.trim() || !sshReady" type="primary" @click="sendCommand">确认下发</el-button>
                <el-button link type="primary" @click="router.push(`/webssh/${selectedDevice.id}`)">完整 WebSSH</el-button>
              </div>
              <div class="console-wrap">
                <WebSSHConsole ref="terminalRef" :device-id="selectedDevice.id" :auto-connect="true" @ready="sshReady = $event" />
              </div>
          </section>
        </div>

        <aside class="operations-column">
          <section class="panel task-panel">
            <header class="panel-header">
              <div><span class="section-kicker">自动化工作流</span><h2>当前任务</h2></div>
              <el-button link type="primary" @click="router.push('/deploy')">任务中心</el-button>
            </header>
            <div v-if="!summary.tasks.items.length" class="empty-state compact">当前无运行任务</div>
            <div v-else class="task-list">
              <button v-for="task in summary.tasks.items.slice(0, 5)" :key="`${task.kind}-${task.id}`" class="task-row" @click="openTask(task.kind)">
                <div class="task-topline">
                  <span class="task-kind">{{ taskKindLabel(task.kind) }}</span>
                  <span class="task-status" :class="task.status">{{ statusLabel(task.status) }}</span>
                </div>
                <strong>{{ task.name }}</strong>
                <div v-if="task.high_risk || task.has_diff" class="task-flags">
                  <span v-if="task.high_risk" class="danger-text">高风险</span>
                  <span v-if="task.has_diff" class="warn-text">配置差异</span>
                </div>
                <div class="progress-track"><i :style="{ width: `${task.progress}%` }"></i></div>
              </button>
            </div>
          </section>

          <section class="panel risk-panel">
            <header class="panel-header">
              <div><span class="section-kicker">风险与建议</span><h2>运维关注项</h2></div>
              <span class="ai-badge" :class="statusClass(summary.services.llm.status)">AI {{ serviceLabel(summary.services.llm.status) }}</span>
            </header>
            <div v-if="!summary.risks.items.length" class="healthy-state"><span>✓</span> 当前没有活动风险</div>
            <button v-for="risk in summary.risks.items" :key="risk.title" class="risk-row" @click="router.push(risk.route)">
              <i :class="risk.level"></i><span><strong>{{ risk.title }}</strong><small>{{ risk.detail }}</small><small class="recommendation">建议：{{ risk.recommendation }}</small></span><b>›</b>
            </button>
            <div class="ai-note">选择拓扑中的设备后，可使用 AI 配置助手生成、校验并填入即时命令；AI 不会自动下发。</div>
          </section>
          <section class="panel ai-config-panel">
            <header class="panel-header">
              <div><span class="section-kicker">智能辅助</span><h2>AI 配置助手</h2></div>
              <span class="meta">{{ selectedDevice ? selectedDevice.hostname : '请选择拓扑设备' }}</span>
            </header>
            <el-input v-model="aiRequirement" type="textarea" :rows="3" :disabled="!selectedDevice" placeholder="描述已选设备需要完成的配置" />
            <div class="command-actions">
              <el-button :disabled="!selectedDevice" :loading="aiLoading" @click="generateAiCommands">生成并校验</el-button>
              <el-button v-if="aiCommands.length" link type="primary" @click="commandText = aiCommands.join('\n')">填入命令</el-button>
            </div>
            <pre v-if="aiCommands.length" class="ai-command-preview">{{ aiCommands.join('\n') }}</pre>
            <p v-else-if="aiError" class="danger-text ai-error">{{ aiError }}</p>
          </section>
        </aside>
      </div>

      <section class="panel activity-panel">
        <header class="panel-header">
          <div><span class="section-kicker">配置差异 / 执行日志</span><h2>最近执行记录</h2></div>
          <div class="panel-actions">
            <span class="meta">数据更新于 {{ formatTime(summary.generated_at) }}</span>
            <el-button link type="warning" @click="router.push('/config-versions?tab=compare')">配置差异 {{ summary.tasks.with_diff }}</el-button>
            <el-button link type="primary" @click="router.push('/system/audit')">审计报告</el-button>
          </div>
        </header>
        <div v-if="!summary.activity.length" class="empty-state compact">暂无审计记录</div>
        <div v-else class="activity-grid">
          <div v-for="item in summary.activity.slice(0, 8)" :key="item.id" class="activity-row">
            <time>{{ formatTime(item.created_at, true) }}</time>
            <span class="log-level" :class="item.result">{{ item.result === 'success' ? 'OK' : 'WARN' }}</span>
            <strong>{{ moduleLabel(item.module) }}</strong>
            <span>{{ actionLabel(item.action) }}</span>
          </div>
        </div>
      </section>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import axios from 'axios'
import { getDashboardSummary, type DashboardLink, type DashboardNode, type DashboardSummary, type DashboardTask } from '../../api/dashboard'
import { ElMessage, ElMessageBox } from 'element-plus'
import { getDevice, type DeviceRecord } from '../../api/device'
import { generateAndValidate } from '../../api/ai'
import WebSSHConsole from '../../components/WebSSHConsole.vue'

const router = useRouter()
const summary = ref<DashboardSummary | null>(null)
const loading = ref(false)
const error = ref('')
const now = ref(new Date())
let clockTimer = 0
const selectedDevice = ref<(DashboardNode & Partial<DeviceRecord>) | null>(null)
const commandText = ref('')
const sshReady = ref(false)
const terminalRef = ref<{ send: (content: string) => boolean } | null>(null)
const aiRequirement = ref('')
const aiLoading = ref(false)
const aiCommands = ref<string[]>([])
const aiError = ref('')

const currentTime = computed(() => now.value.toLocaleString('zh-CN', { hour12: false }))
const onlineRate = computed(() => summary.value?.devices.total ? Math.round(summary.value.devices.online / summary.value.devices.total * 100) : 0)

const layerFor = (node: DashboardNode) => {
  const role = (node.network_role || '').toLowerCase()
  if (/(backbone|external|vpn_rr|骨干)/.test(role)) return 0
  if (/(core|provincial|aggregation|distribution|汇聚)/.test(role)) return 1
  if (/(business|bras|access|接入)/.test(role)) return 2
  if (/(management|switch|edge)/.test(role)) return 3
  if (node.device_type === 'router') return 0
  if (node.device_type === 'switch_l3') return 1
  if (node.device_type === 'switch_l2') return 2
  return 3
}

const topologyNodes = computed(() => {
  const nodes = summary.value?.topology?.nodes || []
  const published = summary.value?.topology?.published_positions || {}
  const layers = [0, 1, 2, 3].map(layer => nodes.filter(node => layerFor(node) === layer))
  return layers.flatMap((items, layer) => items.map((node, index) => {
    const position = published[String(node.id)]
    return {
      ...node,
      x: position ? position.x * 1000 : [110, 360, 640, 890][layer],
      y: position ? position.y * 560 : 55 + (index + 1) * 450 / (items.length + 1),
    }
  }))
})

const topologyLinks = computed(() => {
  const positions = new Map(topologyNodes.value.map(node => [node.id, node]))
  return (summary.value?.topology?.links || []).flatMap((link: DashboardLink) => {
    const source = positions.get(link.source_device_id)
    const target = positions.get(link.target_device_id)
    return source && target ? [{ ...link, x1: source.x, y1: source.y, x2: target.x, y2: target.y }] : []
  })
})

const selectDevice = async (node: DashboardNode) => {
  commandText.value = ''
  sshReady.value = false
  aiRequirement.value = ''
  aiCommands.value = []
  aiError.value = ''
  selectedDevice.value = node
  try {
    const device = await getDevice(node.id) as DeviceRecord
    if (selectedDevice.value?.id === node.id) selectedDevice.value = { ...node, ...device }
  } catch {
    // Keep the selected topology node usable even if optional detail lookup fails.
  }
}

const closeDrawer = () => {
  selectedDevice.value = null
  commandText.value = ''
  sshReady.value = false
  aiRequirement.value = ''
  aiCommands.value = []
  aiError.value = ''
}

const generateAiCommands = async () => {
  if (!selectedDevice.value || !aiRequirement.value.trim()) {
    ElMessage.warning('请输入配置需求。')
    return
  }
  aiLoading.value = true
  aiError.value = ''
  aiCommands.value = []
  try {
    const result = await generateAndValidate({
      natural_language: aiRequirement.value.trim(),
      device_model: selectedDevice.value.model,
    }) as { commands?: string[] }
    aiCommands.value = Array.isArray(result.commands) ? result.commands.filter(Boolean) : []
    if (!aiCommands.value.length) aiError.value = '未生成可填入的 CLI 命令，请调整需求后重试。'
  } catch {
    aiError.value = '配置生成失败，请稍后重试。'
  } finally {
    aiLoading.value = false
  }
}

const sendCommand = async () => {
  if (!selectedDevice.value || !commandText.value.trim() || !sshReady.value) return
  const commands = commandText.value.trim()
  try {
    await ElMessageBox.confirm(
      `目标设备：${selectedDevice.value.hostname}\n\n以下命令将直接通过 SSH 发送：\n${commands}`,
      '确认即时下发',
      { confirmButtonText: '发送命令', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  const input = commands.split(/\r?\n/).map(line => `${line}\r`).join('')
  if (!terminalRef.value?.send(input)) {
    ElMessage.warning('SSH 尚未就绪，请稍后重试。')
    return
  }
  commandText.value = ''
}

const loadSummary = async () => {
  loading.value = true
  error.value = ''
  try {
    summary.value = await getDashboardSummary()
  } catch (cause: unknown) {
    if (!axios.isAxiosError(cause) || cause.response?.status !== 401) error.value = '总览数据加载失败，请检查后端服务后重试。'
  } finally {
    loading.value = false
  }
}

const deviceMark = (type: string) => ({ router: 'R', switch_l3: 'L3', switch_l2: 'L2', firewall: 'FW', server: 'SV' }[type] || 'IP')
const serviceLabel = (status: string) => ({ healthy: '正常', configured: '已配置', not_configured: '未配置', unavailable: '不可用' }[status] || status)
const statusClass = (status: string) => ['healthy', 'configured', 'operational', 'success', 'online'].includes(status) ? 'ok-text' : status === 'not_configured' ? 'muted-text' : 'warn-text'
const statusLabel = (status: string) => ({ pending: '等待中', validating: '校验中', deploying: '下发中', verifying: '验证中', running: '运行中', in_progress: '进行中', success: '已完成', completed: '已完成', failed: '失败', online: '在线', offline: '离线', unknown: '未知' }[status] || status)
const taskKindLabel = (kind: string) => ({ deploy: '配置', background: '后台', inspection: '巡检', patrol: '巡检', ai: 'AI', llm: 'AI', training: '实训' }[kind] || kind)
const moduleLabel = (module: string) => ({ device: '设备', deploy: '配置', monitor: '监控', ai: 'AI', auth: '认证', system: '系统', training: '实训' }[module] || module)
const actionLabel = (action: string) => ({ health_check: '健康检查', login: '用户登录', create: '创建', update: '更新', delete: '删除', deploy: '配置下发' }[action] || action)
const formatTime = (value: string, onlyTime = false) => new Date(value).toLocaleString('zh-CN', { hour12: false, ...(onlyTime ? { hour: '2-digit', minute: '2-digit', second: '2-digit' } : {}) })
const openTask = (kind: DashboardTask['kind']) => router.push(kind === 'training' ? '/training' : kind === 'deploy' ? '/deploy' : '/system/tasks')

onMounted(() => {
  loadSummary()
  clockTimer = window.setInterval(() => { now.value = new Date() }, 1000)
})
onUnmounted(() => window.clearInterval(clockTimer))
</script>

<style scoped>
.dashboard-shell { min-height: 100%; color: #dce8f2; letter-spacing: 0; }
.command-bar { min-height: 66px; display: flex; align-items: center; justify-content: space-between; gap: 24px; padding: 0 2px 14px; border-bottom: 1px solid #273444; }
.eyebrow, .section-kicker, .service-label { display: block; color: #7f93a6; font-size: 11px; line-height: 1.4; }
.environment-name { margin-top: 3px; font-size: 17px; font-weight: 700; }
.status-dot { display: inline-block; width: 8px; height: 8px; margin-left: 8px; border-radius: 50%; background: #7f93a6; box-shadow: 0 0 0 4px rgba(127,147,166,.12); }
.status-dot.operational { background: #55d98c; box-shadow: 0 0 0 4px rgba(85,217,140,.12); }
.status-dot.degraded { background: #f0b45b; box-shadow: 0 0 0 4px rgba(240,180,91,.12); }
.service-strip { display: flex; align-items: center; gap: 24px; min-width: 0; }
.service-item { min-width: 82px; }
.service-item strong { display: block; margin-top: 2px; max-width: 150px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 12px; }
.clock { min-width: 150px; }
.icon-button { width: 34px; height: 34px; border: 1px solid #314459; background: #121d28; color: #a9bdce; font-size: 20px; cursor: pointer; }
.icon-button:hover { border-color: #35c7d7; color: #35c7d7; }
.icon-button:disabled { opacity: .5; cursor: wait; }
.state-panel { min-height: 240px; display: grid; place-items: center; color: #7f93a6; }
.spinner { width: 18px; height: 18px; border: 2px solid #314459; border-top-color: #35c7d7; border-radius: 50%; animation: spin .8s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }
.kpi-grid { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); border-bottom: 1px solid #273444; }
.kpi { min-width: 0; height: 112px; padding: 18px 20px; text-align: left; border: 0; border-right: 1px solid #273444; background: transparent; color: inherit; cursor: pointer; }
.kpi:last-child { border-right: 0; }
.kpi:hover { background: #121d28; }
.kpi span { display: block; color: #8397a9; font-size: 12px; }
.kpi strong { display: inline-block; margin: 7px 8px 2px 0; color: #f4f8fb; font-size: 28px; line-height: 1; }
.kpi small { color: #71879a; font-size: 11px; }
.primary-grid { display: grid; grid-template-columns: minmax(0, 1fr) 380px; border-bottom: 1px solid #273444; }
.panel { min-width: 0; background: #101922; }
.topology-column { min-width: 0; align-self: start; border-right: 1px solid #273444; }
.topology-panel { padding: 18px 20px 12px; }
.panel-header { min-height: 42px; display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; }
.panel-header h2 { margin: 2px 0 0; color: #edf5fa; font-size: 15px; line-height: 1.4; }
.panel-actions { display: flex; align-items: center; gap: 12px; }
.meta { color: #71879a; font-size: 11px; }
.topology-canvas { position: relative; height: 330px; margin-top: 8px; overflow: hidden; background-color: #0d151e; background-image: linear-gradient(#17232f 1px, transparent 1px), linear-gradient(90deg, #17232f 1px, transparent 1px); background-size: 28px 28px; cursor: pointer; }
.topology-canvas svg { width: 100%; height: 100%; }
.topology-links line { stroke: #2a8fa8; stroke-width: 1.5; opacity: .7; }
.topology-links line.down { stroke: #ff6b6b; stroke-dasharray: 6 5; }
.topology-node circle { fill: #163442; stroke: #35c7d7; stroke-width: 3; }
.topology-node.selected circle { stroke: #f0b45b; stroke-width: 5; }
.topology-node circle.online { fill: #174632; stroke: #55d98c; }
.topology-node circle.offline { fill: #4b2529; stroke: #ff6b6b; }
.topology-node circle.maintenance { fill: #4a3820; stroke: #f0b45b; }
.node-type { fill: #eef7fa; font-size: 11px; font-weight: 700; }
.node-name { fill: #b8c8d5; font-size: 11px; }
.topology-legend { position: absolute; right: 12px; bottom: 10px; display: flex; gap: 14px; padding: 7px 9px; background: rgba(11,17,24,.88); color: #7f93a6; font-size: 10px; }
.topology-legend span { display: flex; align-items: center; gap: 5px; }
.legend-dot { width: 7px; height: 7px; border-radius: 50%; background: #7f93a6; }
.legend-dot.online { background: #55d98c; }.legend-dot.offline { background: #ff6b6b; }.legend-dot.unknown { background: #7f93a6; }
.legend-line { width: 16px; border-top: 1px solid #35c7d7; }
.operations-column { display: flex; flex-direction: column; min-width: 0; }
.task-panel, .risk-panel { padding: 18px; }
.task-panel { border-bottom: 1px solid #273444; }
.risk-panel { border-bottom: 1px solid #273444; }
.command-panel { display: flex; flex-direction: column; min-height: 0; padding: 18px 20px; border-top: 1px solid #273444; }
.device-meta { display: flex; flex-wrap: wrap; gap: 7px 10px; margin: 10px 0; color: #8397a9; font-size: 11px; }
.command-actions { display: flex; align-items: center; gap: 8px; margin: 10px 0; }
.console-wrap { min-height: 150px; flex: 1; border: 1px solid #263444; background: #0d151e; }
.ai-config-panel { padding: 16px 18px; }
.ai-command-preview { max-height: 74px; margin: 0; overflow: auto; color: #b8c8d5; font-size: 11px; white-space: pre-wrap; }
.ai-error { margin: 0; font-size: 11px; }
.task-list { margin-top: 12px; }
.task-row { display: block; width: 100%; padding: 10px 0; text-align: left; border: 0; border-bottom: 1px solid #202d39; background: transparent; color: inherit; cursor: pointer; }
.task-row:hover strong { color: #35c7d7; }
.task-row strong { display: block; margin: 5px 0 8px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 12px; }
.task-flags { display: flex; gap: 8px; margin: -2px 0 8px; font-size: 9px; }
.task-topline { display: flex; justify-content: space-between; color: #7f93a6; font-size: 10px; }
.task-status.failed { color: #ff6b6b; }.task-status.success, .task-status.completed { color: #55d98c; }.task-status.pending { color: #f0b45b; }
.progress-track { height: 3px; overflow: hidden; background: #263441; }
.progress-track i { display: block; height: 100%; background: #35c7d7; }
.ai-badge { padding: 3px 7px; border: 1px solid #314459; font-size: 10px; }
.risk-row { display: grid; grid-template-columns: 8px minmax(0, 1fr) auto; align-items: center; gap: 10px; width: 100%; padding: 10px 0; text-align: left; border: 0; border-bottom: 1px solid #202d39; background: transparent; color: inherit; cursor: pointer; }
.risk-row i { width: 7px; height: 28px; background: #f0b45b; }.risk-row i.critical { background: #ff6b6b; }
.risk-row strong, .risk-row small { display: block; }.risk-row strong { font-size: 12px; }.risk-row small { margin-top: 3px; color: #71879a; font-size: 10px; }.risk-row .recommendation { color: #9eb1c0; }
.risk-row b { color: #71879a; font-size: 18px; }
.healthy-state { padding: 14px 0; color: #55d98c; font-size: 12px; }.healthy-state span { margin-right: 7px; }
.ai-note { margin-top: 11px; padding: 9px 10px; border-left: 2px solid #35c7d7; background: #121f29; color: #8397a9; font-size: 10px; line-height: 1.6; }
.activity-panel { padding: 16px 20px 20px; }
.activity-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); column-gap: 28px; margin-top: 8px; }
.activity-row { display: grid; grid-template-columns: 72px 38px 64px minmax(0, 1fr); align-items: center; gap: 9px; min-width: 0; padding: 8px 0; border-bottom: 1px solid #202d39; font-size: 11px; }
.activity-row time { color: #71879a; }.activity-row strong { color: #a9bdce; }.activity-row > span:last-child { overflow: hidden; color: #7f93a6; text-overflow: ellipsis; white-space: nowrap; }
.log-level { color: #f0b45b; font-size: 9px; font-weight: 700; }.log-level.success { color: #55d98c; }
.empty-state { min-height: 360px; display: grid; place-items: center; color: #667b8e; font-size: 12px; }.empty-state.compact { min-height: 80px; }
.ok-text { color: #55d98c !important; }.cyan-text { color: #35c7d7 !important; }.warn-text { color: #f0b45b !important; }.danger-text { color: #ff6b6b !important; }.muted-text { color: #7f93a6 !important; }

@media (max-width: 1200px) {
  .kpi-grid { grid-template-columns: repeat(3, 1fr); }
  .kpi:nth-child(3) { border-right: 0; }.kpi:nth-child(-n+3) { border-bottom: 1px solid #273444; }
  .primary-grid { grid-template-columns: 1fr; }
  .topology-column { border-right: 0; border-bottom: 1px solid #273444; }
  .operations-column { display: grid; grid-template-columns: 1fr 1fr; }
  .task-panel { border-right: 1px solid #273444; }
  .ai-config-panel { grid-column: 1 / -1; border-top: 1px solid #273444; }
}
@media (max-width: 760px) {
  .command-bar, .service-strip { align-items: flex-start; }.command-bar { flex-direction: column; }.service-strip { width: 100%; flex-wrap: wrap; gap: 12px 20px; }
  .clock { min-width: 130px; }.kpi-grid { grid-template-columns: repeat(2, 1fr); }.kpi:nth-child(2n) { border-right: 0; }.kpi { border-bottom: 1px solid #273444; }
  .operations-column, .activity-grid { grid-template-columns: 1fr; }.task-panel { border-right: 0; border-bottom: 1px solid #273444; }
  .topology-panel { padding: 14px 10px 10px; }.topology-canvas { height: 360px; }.meta { display: none; }
  .activity-row { grid-template-columns: 62px 34px 52px minmax(0, 1fr); gap: 6px; }
}
</style>
