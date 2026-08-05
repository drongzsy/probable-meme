<template>
  <div class="topology-page">
    <div class="topology-toolbar">
      <div class="toolbar-actions">
        <el-button type="primary" @click="loadTopology" :loading="loading">刷新</el-button>
        <el-button type="success" @click="runDiscover" :loading="discovering">运行态校验</el-button>
        <el-button v-if="canConfirmRuntimeBaseline" type="warning" @click="confirmRuntimeBaseline">确认eNSP基线</el-button>
        <el-button @click="selectExcel">导入Excel基线</el-button>
        <el-button @click="openVersions">版本记录</el-button>
        <el-button @click="saveDraft">保存草稿</el-button>
        <el-button @click="restorePublished">恢复已发布布局</el-button>
        <el-button type="primary" @click="publishToDashboard">发布到运维总览</el-button>
        <input ref="fileInput" class="file-input" type="file" accept=".xlsx" @change="onExcelSelected">
      </div>
      <div class="toolbar-counts">
        <el-tag type="info">设备 {{ nodes.length }}</el-tag>
        <el-tag type="success">基线链路 {{ baselineEdgeCount }}</el-tag>
      </div>
    </div>

    <div v-if="runtimeCheck" class="runtime-status">
      <el-tag :type="runtimeCheck.status === 'matched' ? 'success' : runtimeCheck.status === 'partial' ? 'warning' : 'danger'">
        {{ runtimeStatusText }}
      </el-tag>
      <span>SSH {{ runtimeCheck.ssh_success }}/{{ runtimeCheck.ssh_success + runtimeCheck.ssh_failed }}</span>
      <span>缺失 {{ runtimeCheck.diff.missing.length }}</span>
      <span>新增 {{ runtimeCheck.diff.unexpected.length }}</span>
      <span v-if="runtimeCheck.created_at">{{ formatTime(runtimeCheck.created_at) }}</span>
      <span v-if="discoverResult">{{ discoverResult }}</span>
    </div>

    <div ref="graphContainer" class="graph-container"></div>
    <div v-if="!nodes.length && !loading" class="empty-state">
      暂无拓扑数据，请先添加设备
    </div>

    <el-dialog v-model="importDialogVisible" title="Excel基线导入预检" width="min(640px, 92vw)">
      <div v-if="importPreview" class="import-preview">
        <el-alert
          :type="importPreview.is_valid ? 'success' : 'error'"
          :closable="false"
          :title="importPreview.is_valid ? '校验通过' : '校验失败'"
        />
        <div class="preview-counts">
          <span>设备 {{ importPreview.current_device_count }} → {{ importPreview.device_count }}</span>
          <span>链路 {{ importPreview.current_link_count }} → {{ importPreview.link_count }}</span>
          <span v-if="importPreview.replaced_link_count" class="replacement-warning">
            将替换 {{ importPreview.replaced_link_count }} 条现有基线链路
          </span>
          <span>已忽略敏感列 {{ importPreview.ignored_sensitive_columns.length }}</span>
        </div>
        <el-table v-if="importPreview.issues.length" :data="importPreview.issues" max-height="260">
          <el-table-column prop="code" label="规则" width="190" />
          <el-table-column prop="message" label="问题" />
          <el-table-column prop="row" label="行" width="70" />
        </el-table>
      </div>
      <template #footer>
        <el-button @click="importDialogVisible = false">取消</el-button>
        <el-button type="primary" :disabled="!importPreview?.is_valid" :loading="importing" @click="confirmImport">
          确认导入并创建版本
        </el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="versionsVisible" title="拓扑基线版本" width="min(860px, 94vw)">
      <el-table
        :data="versions"
        :empty-text="versionsLoading ? '加载中...' : '暂无版本记录'"
        max-height="460"
      >
        <el-table-column prop="version" label="版本" width="80">
          <template #default="scope">v{{ scope.row.version }}</template>
        </el-table-column>
        <el-table-column prop="source_name" label="来源" min-width="180" />
        <el-table-column prop="source_type" label="类型" width="100" />
        <el-table-column label="变更" min-width="220">
          <template #default="scope">{{ versionSummary(scope.row) }}</template>
        </el-table-column>
        <el-table-column label="时间" width="170">
          <template #default="scope">{{ formatTime(scope.row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="90" fixed="right">
          <template #default="scope">
            <el-button link type="danger" @click="rollbackVersion(scope.row.version)">回滚</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, onMounted, onUnmounted, nextTick } from 'vue'
import { ElMessage } from 'element-plus/es/components/message/index'
import { ElMessageBox } from 'element-plus/es/components/message-box/index'
import {
  discoverTopologyLinks,
  confirmRuntimeTopologyBaseline,
  getDevices,
  getLatestRuntimeCheck,
  getTopologies,
  getTopologyLinks,
  getTopologyLayout,
  getTopologyVersions,
  importTopologyBaseline,
  publishTopologyLayout,
  rollbackTopologyVersion,
  saveTopologyLayoutDraft,
  validateTopologyImport,
  type DeviceRecord,
  type ImportPreview,
  type RuntimeCheckResult,
  type TopologyLinkRecord,
  type TopologyLayoutPosition,
  type TopologyRuntimeDiff,
  type TopologyVersion,
} from '../../api/device'

interface GraphNode {
  id: string
  label: string
  status: string
  type: string
  model: string
  mgmt_ip: string
  network_role?: string
}

interface GraphEdge {
  source: string
  target: string
  source_name: string
  target_name: string
  source_interface: string
  target_interface: string
  source_ip?: string
  target_ip?: string
  link_type: string
  status: string
  bandwidth: string
  discovery_source: string
  runtime_diff?: 'missing' | 'unexpected'
}

const graphContainer = ref<HTMLElement>()
const fileInput = ref<HTMLInputElement>()
const nodes = ref<GraphNode[]>([])
const edges = ref<GraphEdge[]>([])
const loading = ref(false)
const discovering = ref(false)
const discoverResult = ref('')
const topologyId = ref(0)
const selectedExcel = ref<File>()
const importPreview = ref<ImportPreview>()
const importDialogVisible = ref(false)
const importing = ref(false)
const versionsVisible = ref(false)
const versionsLoading = ref(false)
const versions = ref<TopologyVersion[]>([])
const runtimeCheck = ref<RuntimeCheckResult | null>(null)
const draftPositions = ref<Record<string, TopologyLayoutPosition>>({})
const renderedPositions = ref<Record<string, TopologyLayoutPosition>>({})

const canConfirmRuntimeBaseline = computed(() => Boolean(
  runtimeCheck.value
  && runtimeCheck.value.ssh_failed === 0
  && runtimeCheck.value.ssh_success === nodes.value.length
  && runtimeCheck.value.links.length,
))

const baselineEdgeCount = computed(() => edges.value.filter(edge => edge.runtime_diff !== 'unexpected').length)
const runtimeStatusText = computed(() => ({
  matched: '运行态与基线一致',
  different: '检测到运行态差异',
  partial: '部分设备校验失败',
}[runtimeCheck.value?.status || 'matched']))

const edgeKey = (source: string, sourceInterface: string, target: string, targetInterface: string) =>
  [source + ':' + sourceInterface, target + ':' + targetInterface].sort().join('|')

const applyRuntimeDiff = (baseEdges: GraphEdge[], diff?: TopologyRuntimeDiff) => {
  if (!diff) return baseEdges
  const missing = new Set(diff.missing.map(link => edgeKey(
    link.source_device, link.source_interface, link.target_device, link.target_interface,
  )))
  const nodeIds = new Map(nodes.value.map(node => [node.label, node.id]))
  const decorated: GraphEdge[] = baseEdges.map(edge => ({
    ...edge,
    runtime_diff: missing.has(edgeKey(edge.source_name, edge.source_interface, edge.target_name, edge.target_interface))
      ? 'missing' as const
      : undefined,
  }))
  for (const link of diff.unexpected) {
    const source = nodeIds.get(link.source_device)
    const target = nodeIds.get(link.target_device)
    if (!source || !target) continue
    decorated.push({
      source,
      target,
      source_name: link.source_device,
      target_name: link.target_device,
      source_interface: link.source_interface,
      target_interface: link.target_interface,
      source_ip: link.source_ip,
      target_ip: link.target_ip,
      link_type: 'physical',
      status: 'up',
      bandwidth: '',
      discovery_source: 'lldp',
      runtime_diff: 'unexpected',
    })
  }
  return decorated
}

const loadTopology = async () => {
  loading.value = true
  try {
    const topologies = await getTopologies()
    if (!topologies || !topologies.length) return

    topologyId.value = topologies[0].id
    const [devices, links, latestCheck, layout] = await Promise.all([
      getDevices({ topology_id: topologyId.value }),
      getTopologyLinks(topologyId.value),
      getLatestRuntimeCheck(topologyId.value),
      getTopologyLayout(topologyId.value),
    ])

    nodes.value = devices.map((d: DeviceRecord) => ({
      id: String(d.id),
      label: d.hostname,
      status: d.status,
      type: d.device_type,
      model: d.model || '',
      mgmt_ip: d.mgmt_ip,
      network_role: d.network_role
    }))

    const names = new Map(devices.map(device => [device.id, device.hostname]))
    const baseEdges = links.map((l: TopologyLinkRecord) => ({
      source: String(l.source_device_id),
      target: String(l.target_device_id),
      source_name: names.get(l.source_device_id) || String(l.source_device_id),
      target_name: names.get(l.target_device_id) || String(l.target_device_id),
      source_interface: l.source_interface,
      target_interface: l.target_interface,
      source_ip: l.source_ip,
      target_ip: l.target_ip,
      link_type: l.link_type || 'physical',
      status: l.status,
      bandwidth: l.bandwidth || '',
      discovery_source: l.discovery_source || ''
    }))
    runtimeCheck.value = latestCheck
    edges.value = applyRuntimeDiff(baseEdges, latestCheck?.diff)
    draftPositions.value = layout.draft_positions

    await nextTick()
    renderGraph()
  } catch {
    ElMessage.error('加载拓扑失败')
  } finally {
    loading.value = false
  }
}

const currentPositions = () => Object.fromEntries(nodes.value.map(node => [
  node.id,
  draftPositions.value[node.id] || renderedPositions.value[node.id],
]).filter(([, position]) => Boolean(position))) as Record<string, TopologyLayoutPosition>

const saveDraft = async () => {
  if (!topologyId.value) return
  try {
    const layout = await saveTopologyLayoutDraft(topologyId.value, currentPositions())
    draftPositions.value = layout.draft_positions
    ElMessage.success('拓扑草稿已保存')
  } catch {
    ElMessage.error('拓扑草稿保存失败')
  }
}

const restorePublished = async () => {
  if (!topologyId.value) return
  try {
    const layout = await getTopologyLayout(topologyId.value)
    draftPositions.value = layout.published_positions
    renderGraph()
    ElMessage.success('已恢复已发布布局')
  } catch {
    ElMessage.error('恢复已发布布局失败')
  }
}

const publishToDashboard = async () => {
  if (!topologyId.value) return
  try {
    const saved = await saveTopologyLayoutDraft(topologyId.value, currentPositions())
    draftPositions.value = saved.draft_positions
    const layout = await publishTopologyLayout(topologyId.value)
    draftPositions.value = layout.published_positions
    ElMessage.success('已发布到运维总览')
  } catch {
    ElMessage.error('发布到运维总览失败')
  }
}

const runDiscover = async () => {
  if (!topologyId.value) {
    ElMessage.warning('请先加载拓扑')
    return
  }
  discovering.value = true
  discoverResult.value = ''
  try {
    const result = await discoverTopologyLinks(topologyId.value)
    discoverResult.value = `采集${result.discovered}条运行态链路，未修改基线`
    if (result.errors && result.errors.length) {
      ElMessage.warning(`部分设备发现失败: ${result.errors.length}个错误`)
    }
    await loadTopology()
    ElMessage.success('运行态校验完成')
  } catch {
    ElMessage.error('运行态校验失败')
  } finally {
    discovering.value = false
  }
}

const confirmRuntimeBaseline = async () => {
  if (!topologyId.value || !runtimeCheck.value || !canConfirmRuntimeBaseline.value) return
  try {
    await ElMessageBox.confirm(
      `将以本次 eNSP 运行态校验的 ${runtimeCheck.value.links.length} 条链路替换当前基线，并创建可回滚版本。`,
      '确认固化 eNSP 基线',
      { type: 'warning', confirmButtonText: '确认固化', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    const result = await confirmRuntimeTopologyBaseline(topologyId.value, runtimeCheck.value.check_id)
    await loadTopology()
    ElMessage.success(`已固化 eNSP 基线 v${result.version}，共 ${result.link_count} 条链路`)
  } catch {
    ElMessage.error('eNSP 基线固化失败')
  }
}

const selectExcel = () => fileInput.value?.click()

const onExcelSelected = async (event: Event) => {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file || !topologyId.value) return
  selectedExcel.value = file
  try {
    importPreview.value = await validateTopologyImport(topologyId.value, file)
    importDialogVisible.value = true
  } catch {
    ElMessage.error('Excel基线校验失败')
  }
}

const confirmImport = async () => {
  if (!selectedExcel.value || !importPreview.value?.is_valid) return
  importing.value = true
  try {
    await importTopologyBaseline(topologyId.value, selectedExcel.value)
    importDialogVisible.value = false
    await loadTopology()
    ElMessage.success('基线导入完成，已创建新版本')
  } catch {
    ElMessage.error('基线导入失败')
  } finally {
    importing.value = false
  }
}

const openVersions = async () => {
  if (!topologyId.value) return
  versionsVisible.value = true
  versionsLoading.value = true
  try {
    versions.value = await getTopologyVersions(topologyId.value)
  } catch {
    ElMessage.error('版本记录加载失败')
  } finally {
    versionsLoading.value = false
  }
}

const rollbackVersion = async (version: number) => {
  try {
    await ElMessageBox.confirm(
      `确认将拓扑基线回滚到 v${version}？系统会先保留当前版本记录。`,
      '回滚拓扑基线',
      { type: 'warning', confirmButtonText: '确认回滚', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    await rollbackTopologyVersion(topologyId.value, version)
    await Promise.all([loadTopology(), openVersions()])
    ElMessage.success(`已回滚到 v${version}`)
  } catch {
    ElMessage.error(`回滚到 v${version} 失败`)
  }
}

const versionSummary = (version: TopologyVersion) => {
  const summary = version.summary
  return `设备 +${summary.added_devices || 0}/-${summary.removed_devices || 0}/改${summary.changed_devices || 0}，链路 +${summary.added_links || 0}/-${summary.removed_links || 0}/改${summary.changed_links || 0}`
}

const formatTime = (value: string) => new Date(value).toLocaleString('zh-CN', { hour12: false })

// ==================== Hierarchical Layout ====================
// eNSP拓扑层次结构：骨干层 → 汇聚层 → 接入层 → 边缘层

interface LayoutNode extends GraphNode {
  x: number
  y: number
  layer: number
  layerIndex: number
  layerSize: number
}

// 层名称
const LAYER_NAMES = ['核心层', '汇聚层', '接入层', '管理层']
const ROLE_LAYERS: Record<string, number> = {
  core: 0,
  core_router: 0,
  backbone_router: 0,
  provincial_router: 0,
  vpn_rr: 0,
  aggregation: 1,
  bras: 1,
  external_router: 1,
  access: 2,
  business_switch: 2,
  management_switch: 3,
}
const nodeLayer = (node: GraphNode) => {
  const roleLayer = node.network_role ? ROLE_LAYERS[node.network_role] : undefined
  return roleLayer ?? (node.type === 'switch_l2' ? 2 : node.type === 'server' ? 3 : 1)
}
const layoutMetrics = (width: number) => {
  const left = width < 600 ? 50 : 80
  const right = width >= 900 ? 260 : left
  const available = Math.max(1, width - left - right)
  return { left, available, maxColumns: Math.max(1, Math.floor(available / 120) + 1) }
}

// 设备类型图标
const DEVICE_ICONS: Record<string, string> = {
  router: 'R',
  switch_l3: 'S3',
  switch_l2: 'S2',
  firewall: 'F',
  server: 'SV',
  other: '?',
}

// 设备类型颜色
const DEVICE_TYPE_COLORS: Record<string, string> = {
  router: '#1890ff',
  switch_l3: '#52c41a',
  switch_l2: '#73d13d',
  firewall: '#ff4d4f',
  server: '#722ed1',
  other: '#d9d9d9',
}

// 状态颜色
const STATUS_COLORS: Record<string, string> = {
  online: '#52c41a',
  offline: '#d9d9d9',
  maintenance: '#faad14',
  unknown: '#bfbfbf',
}

function computeHierarchicalLayout(
  graphNodes: GraphNode[],
  width: number,
  height: number
): LayoutNode[] {
  const result: LayoutNode[] = []

  const layers: Record<number, GraphNode[]> = { 0: [], 1: [], 2: [], 3: [] }

  graphNodes.forEach(n => {
    layers[nodeLayer(n)].push(n)
  })

  const { left, available, maxColumns } = layoutMetrics(width)
  const rows = Object.entries(layers)
    .filter(([, layerNodes]) => layerNodes.length)
    .flatMap(([layer, layerNodes]) => {
      const sorted = [...layerNodes].sort((a, b) => a.label.localeCompare(b.label))
      const chunks: Array<{ layer: number; nodes: GraphNode[] }> = []
      for (let index = 0; index < sorted.length; index += maxColumns) {
        chunks.push({ layer: Number(layer), nodes: sorted.slice(index, index + maxColumns) })
      }
      return chunks
    })
  const topPadding = 70
  const bottomPadding = 70
  const usableHeight = Math.max(1, height - topPadding - bottomPadding)

  rows.forEach((row, rowIndex) => {
    const y = rows.length === 1
      ? height / 2
      : topPadding + rowIndex * (usableHeight / (rows.length - 1))
    const spacing = row.nodes.length === 1 ? 0 : available / (row.nodes.length - 1)
    row.nodes.forEach((node, index) => {
      result.push({
        ...node,
        x: row.nodes.length === 1 ? left + available / 2 : left + index * spacing,
        y,
        layer: row.layer,
        layerIndex: index,
        layerSize: row.nodes.length,
      })
    })
  })

  return result
}

const renderGraph = () => {
  if (!graphContainer.value || !nodes.value.length) return

  const container = graphContainer.value
  container.innerHTML = ''

  const width = container.clientWidth || 1200
  const minimumHeight = container.clientHeight || 600
  const { maxColumns } = layoutMetrics(width)
  const layerCounts = nodes.value.reduce<Record<number, number>>((counts, node) => {
    const layer = nodeLayer(node)
    counts[layer] = (counts[layer] || 0) + 1
    return counts
  }, {})
  const rowCount = Object.values(layerCounts).reduce((sum, count) => sum + Math.ceil(count / maxColumns), 0)
  const height = Math.max(minimumHeight, rowCount * 110 + 100)

  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
  svg.setAttribute('width', '100%')
  svg.setAttribute('height', String(height))
  svg.setAttribute('viewBox', `0 0 ${width} ${height}`)
  svg.style.background = '#fafafa'

  // 计算层次布局
  const layoutNodes = computeHierarchicalLayout(nodes.value, width, height)

  // 构建位置映射
  const nodePositions: Record<string, { x: number; y: number }> = {}
  layoutNodes.forEach(n => { nodePositions[n.id] = { x: n.x, y: n.y } })
  layoutNodes.forEach(node => {
    const saved = draftPositions.value[node.id]
    if (saved) nodePositions[node.id] = { x: saved.x * width, y: saved.y * height }
  })
  renderedPositions.value = Object.fromEntries(Object.entries(nodePositions).map(([id, position]) => [
    id,
    { x: position.x / width, y: position.y / height },
  ]))

  // ==================== 绘制层标签 ====================
  const layerGroup = document.createElementNS('http://www.w3.org/2000/svg', 'g')
  const usedLayers = [...new Set(layoutNodes.map(n => n.layer))].sort()

  usedLayers.forEach((layer, idx) => {
    const layerNodes = layoutNodes.filter(n => n.layer === layer)
    if (layerNodes.length === 0) return

    const y = layerNodes[0].y
    const text = document.createElementNS('http://www.w3.org/2000/svg', 'text')
    text.setAttribute('x', '20')
    text.setAttribute('y', String(y + 4))
    text.setAttribute('font-size', '13')
    text.setAttribute('font-weight', 'bold')
    text.setAttribute('fill', '#999')
    text.textContent = LAYER_NAMES[layer] || `Layer ${layer}`
    layerGroup.appendChild(text)

    // 层分隔线
    const line = document.createElementNS('http://www.w3.org/2000/svg', 'line')
    line.setAttribute('x1', '20')
    line.setAttribute('y1', String(y - 35))
    line.setAttribute('x2', String(width - 20))
    line.setAttribute('y2', String(y - 35))
    line.setAttribute('stroke', '#f0f0f0')
    line.setAttribute('stroke-width', '1')
    line.setAttribute('stroke-dasharray', '4,4')
    layerGroup.appendChild(line)
  })
  svg.appendChild(layerGroup)

  // ==================== 绘制链路 ====================
  const edgeGroup = document.createElementNS('http://www.w3.org/2000/svg', 'g')
  const edgeLines: Array<{ edge: GraphEdge; line: SVGLineElement }> = []

  const updateEdgeLine = (line: SVGLineElement, edge: GraphEdge) => {
    const sourcePos = nodePositions[edge.source]
    const targetPos = nodePositions[edge.target]
    if (!sourcePos || !targetPos) return
    const dx = targetPos.x - sourcePos.x
    const dy = targetPos.y - sourcePos.y
    const dist = Math.sqrt(dx * dx + dy * dy)
    const offsetX = dist > 0 ? (dx / dist) * 28 : 0
    const offsetY = dist > 0 ? (dy / dist) * 28 : 0
    line.setAttribute('x1', String(sourcePos.x + offsetX))
    line.setAttribute('y1', String(sourcePos.y + offsetY))
    line.setAttribute('x2', String(targetPos.x - offsetX))
    line.setAttribute('y2', String(targetPos.y - offsetY))
  }

  edges.value.forEach(edge => {
    const sourcePos = nodePositions[edge.source]
    const targetPos = nodePositions[edge.target]
    if (!sourcePos || !targetPos) return

    const line = document.createElementNS('http://www.w3.org/2000/svg', 'line')

    updateEdgeLine(line, edge)

    // 链路样式
    if (edge.runtime_diff === 'missing') {
      line.setAttribute('stroke', '#d9363e')
      line.setAttribute('stroke-width', '3')
      line.setAttribute('stroke-dasharray', '8,4')
    } else if (edge.runtime_diff === 'unexpected') {
      line.setAttribute('stroke', '#d97706')
      line.setAttribute('stroke-width', '3')
    } else if (edge.status !== 'up') {
      line.setAttribute('stroke', '#d9d9d9')
      line.setAttribute('stroke-width', '2')
      line.setAttribute('stroke-dasharray', '6,4')
    } else if (edge.link_type === 'management') {
      line.setAttribute('stroke', '#aaaaaa')
      line.setAttribute('stroke-width', '1.5')
      line.setAttribute('stroke-dasharray', '6,4')
    } else {
      line.setAttribute('stroke', '#1890ff')
      line.setAttribute('stroke-width', '2.5')
    }

    edgeGroup.appendChild(line)
    edgeLines.push({ edge, line })

    const edgeTitle = document.createElementNS('http://www.w3.org/2000/svg', 'title')
    edgeTitle.textContent = [
      `${edge.source_name} ${edge.source_interface} ↔ ${edge.target_name} ${edge.target_interface}`,
      `互联地址: ${edge.source_ip || '-'} ↔ ${edge.target_ip || '-'}`,
      `来源: ${edge.discovery_source || '-'}`,
      edge.runtime_diff === 'missing' ? '运行态差异: 基线链路缺失' : '',
      edge.runtime_diff === 'unexpected' ? '运行态差异: 发现非基线链路' : '',
    ].filter(Boolean).join('\n')
    line.appendChild(edgeTitle)

  })
  svg.appendChild(edgeGroup)

  // ==================== 绘制设备节点 ====================
  const nodeGroup = document.createElementNS('http://www.w3.org/2000/svg', 'g')
  const nodeElements: Record<string, SVGElement[]> = {}
  let activeNodeId = ''
  let activePointerId = -1

  const updateNode = (nodeId: string) => {
    const position = nodePositions[nodeId]
    if (!position) return
    nodeElements[nodeId]?.forEach((element, index) => {
      element.setAttribute('x', String(position.x))
      if (element.tagName === 'circle') element.setAttribute('cx', String(position.x))
      if (element.tagName === 'circle') element.setAttribute('cy', String(position.y))
      if (element.tagName === 'text') element.setAttribute('y', String(position.y + [1, 40, 54][index - 2]))
    })
    edgeLines.filter(({ edge }) => edge.source === nodeId || edge.target === nodeId)
      .forEach(({ edge, line }) => updateEdgeLine(line, edge))
  }

  svg.addEventListener('pointermove', event => {
    if (!activeNodeId) return
    const rect = svg.getBoundingClientRect()
    const x = Math.min(width - 36, Math.max(36, (event.clientX - rect.left) * width / rect.width))
    const y = Math.min(height - 60, Math.max(36, (event.clientY - rect.top) * height / rect.height))
    nodePositions[activeNodeId] = { x, y }
    draftPositions.value[activeNodeId] = { x: x / width, y: y / height }
    renderedPositions.value[activeNodeId] = draftPositions.value[activeNodeId]
    updateNode(activeNodeId)
  })
  svg.addEventListener('pointerup', () => {
    activeNodeId = ''
    activePointerId = -1
  })

  layoutNodes.forEach(node => {
    const pos = nodePositions[node.id]
    if (!pos) return

    const g = document.createElementNS('http://www.w3.org/2000/svg', 'g')
    g.setAttribute('cursor', 'pointer')
    g.addEventListener('pointerdown', event => {
      activeNodeId = node.id
      activePointerId = event.pointerId
      g.setPointerCapture(event.pointerId)
      event.preventDefault()
    })

    // 设备类型颜色边框
    const typeColor = DEVICE_TYPE_COLORS[node.type] || '#d9d9d9'
    const statusColor = STATUS_COLORS[node.status] || '#d9d9d9'

    // 外圈（设备类型颜色）
    const outerCircle = document.createElementNS('http://www.w3.org/2000/svg', 'circle')
    outerCircle.setAttribute('cx', String(pos.x))
    outerCircle.setAttribute('cy', String(pos.y))
    outerCircle.setAttribute('r', '28')
    outerCircle.setAttribute('fill', 'white')
    outerCircle.setAttribute('stroke', typeColor)
    outerCircle.setAttribute('stroke-width', '3')
    g.appendChild(outerCircle)

    // 内圈（状态颜色）
    const innerCircle = document.createElementNS('http://www.w3.org/2000/svg', 'circle')
    innerCircle.setAttribute('cx', String(pos.x))
    innerCircle.setAttribute('cy', String(pos.y))
    innerCircle.setAttribute('r', '22')
    innerCircle.setAttribute('fill', statusColor)
    innerCircle.setAttribute('stroke', typeColor)
    innerCircle.setAttribute('stroke-width', '2')
    g.appendChild(innerCircle)

    // 设备类型图标
    const icon = DEVICE_ICONS[node.type] || '?'
    const iconText = document.createElementNS('http://www.w3.org/2000/svg', 'text')
    iconText.setAttribute('x', String(pos.x))
    iconText.setAttribute('y', String(pos.y + 1))
    iconText.setAttribute('text-anchor', 'middle')
    iconText.setAttribute('dominant-baseline', 'middle')
    iconText.setAttribute('font-size', '12')
    iconText.setAttribute('font-weight', 'bold')
    iconText.setAttribute('fill', node.status === 'online' ? '#fff' : '#666')
    iconText.textContent = icon
    g.appendChild(iconText)

    // 主机名标签
    const hostname = document.createElementNS('http://www.w3.org/2000/svg', 'text')
    hostname.setAttribute('x', String(pos.x))
    hostname.setAttribute('y', String(pos.y + 40))
    hostname.setAttribute('text-anchor', 'middle')
    hostname.setAttribute('font-size', '12')
    hostname.setAttribute('font-weight', 'bold')
    hostname.setAttribute('fill', '#333')
    hostname.textContent = node.label
    g.appendChild(hostname)

    // IP地址标签
    const ipText = document.createElementNS('http://www.w3.org/2000/svg', 'text')
    ipText.setAttribute('x', String(pos.x))
    ipText.setAttribute('y', String(pos.y + 54))
    ipText.setAttribute('text-anchor', 'middle')
    ipText.setAttribute('font-size', '10')
    ipText.setAttribute('fill', '#999')
    ipText.textContent = node.mgmt_ip
    g.appendChild(ipText)

    // Tooltip
    const title = document.createElementNS('http://www.w3.org/2000/svg', 'title')
    title.textContent = [
      `主机名: ${node.label}`,
      `IP: ${node.mgmt_ip}`,
      `类型: ${node.type}`,
      `角色: ${node.network_role || '-'}`,
      `状态: ${node.status}`,
      `型号: ${node.model || '-'}`,
    ].join('\n')
    g.appendChild(title)

    nodeElements[node.id] = [outerCircle, innerCircle, iconText, hostname, ipText]

    nodeGroup.appendChild(g)
  })
  svg.appendChild(nodeGroup)

  // ==================== 图例 ====================
  const legend = document.createElementNS('http://www.w3.org/2000/svg', 'g')
  legend.setAttribute('transform', `translate(${width - 220}, 16)`)
  if (width < 900) legend.setAttribute('display', 'none')

  const legendBg = document.createElementNS('http://www.w3.org/2000/svg', 'rect')
  legendBg.setAttribute('x', '0')
  legendBg.setAttribute('y', '0')
  legendBg.setAttribute('width', '204')
  legendBg.setAttribute('height', '210')
  legendBg.setAttribute('fill', 'rgba(255,255,255,0.95)')
  legendBg.setAttribute('stroke', '#e8e8e8')
  legendBg.setAttribute('rx', '6')
  legend.appendChild(legendBg)

  // 标题
  const legendTitle = document.createElementNS('http://www.w3.org/2000/svg', 'text')
  legendTitle.setAttribute('x', '12')
  legendTitle.setAttribute('y', '20')
  legendTitle.setAttribute('font-size', '12')
  legendTitle.setAttribute('font-weight', 'bold')
  legendTitle.setAttribute('fill', '#333')
  legendTitle.textContent = '图例'
  legend.appendChild(legendTitle)

  // 设备类型
  const typeTitle = document.createElementNS('http://www.w3.org/2000/svg', 'text')
  typeTitle.setAttribute('x', '12')
  typeTitle.setAttribute('y', '42')
  typeTitle.setAttribute('font-size', '10')
  typeTitle.setAttribute('fill', '#666')
  typeTitle.textContent = '设备类型:'
  legend.appendChild(typeTitle)

  const typeItems = [
    { color: '#1890ff', label: '路由器' },
    { color: '#52c41a', label: '三层交换机' },
    { color: '#ff4d4f', label: '防火墙' },
    { color: '#722ed1', label: '服务器' },
  ]

  typeItems.forEach((item, i) => {
    const y = 58 + i * 18
    const circle = document.createElementNS('http://www.w3.org/2000/svg', 'circle')
    circle.setAttribute('cx', '20')
    circle.setAttribute('cy', String(y))
    circle.setAttribute('r', '5')
    circle.setAttribute('fill', item.color)
    legend.appendChild(circle)

    const text = document.createElementNS('http://www.w3.org/2000/svg', 'text')
    text.setAttribute('x', '32')
    text.setAttribute('y', String(y + 4))
    text.setAttribute('font-size', '10')
    text.setAttribute('fill', '#333')
    text.textContent = item.label
    legend.appendChild(text)
  })

  // 链路类型
  const linkTitle = document.createElementNS('http://www.w3.org/2000/svg', 'text')
  linkTitle.setAttribute('x', '12')
  linkTitle.setAttribute('y', '138')
  linkTitle.setAttribute('font-size', '10')
  linkTitle.setAttribute('fill', '#666')
  linkTitle.textContent = '链路类型:'
  legend.appendChild(linkTitle)

  // 业务链路
  const bizLine = document.createElementNS('http://www.w3.org/2000/svg', 'line')
  bizLine.setAttribute('x1', '16')
  bizLine.setAttribute('y1', '155')
  bizLine.setAttribute('x2', '56')
  bizLine.setAttribute('y2', '155')
  bizLine.setAttribute('stroke', '#1890ff')
  bizLine.setAttribute('stroke-width', '2.5')
  legend.appendChild(bizLine)

  const bizLabel = document.createElementNS('http://www.w3.org/2000/svg', 'text')
  bizLabel.setAttribute('x', '64')
  bizLabel.setAttribute('y', '159')
  bizLabel.setAttribute('font-size', '10')
  bizLabel.setAttribute('fill', '#333')
  bizLabel.textContent = '业务链路'
  legend.appendChild(bizLabel)

  // 管理链路
  const mgmtLine = document.createElementNS('http://www.w3.org/2000/svg', 'line')
  mgmtLine.setAttribute('x1', '16')
  mgmtLine.setAttribute('y1', '175')
  mgmtLine.setAttribute('x2', '56')
  mgmtLine.setAttribute('y2', '175')
  mgmtLine.setAttribute('stroke', '#aaaaaa')
  mgmtLine.setAttribute('stroke-width', '1.5')
  mgmtLine.setAttribute('stroke-dasharray', '6,4')
  legend.appendChild(mgmtLine)

  const mgmtLabel = document.createElementNS('http://www.w3.org/2000/svg', 'text')
  mgmtLabel.setAttribute('x', '64')
  mgmtLabel.setAttribute('y', '179')
  mgmtLabel.setAttribute('font-size', '10')
  mgmtLabel.setAttribute('fill', '#333')
  mgmtLabel.textContent = '管理链路'
  legend.appendChild(mgmtLabel)

  // 故障链路
  const downLine = document.createElementNS('http://www.w3.org/2000/svg', 'line')
  downLine.setAttribute('x1', '16')
  downLine.setAttribute('y1', '195')
  downLine.setAttribute('x2', '56')
  downLine.setAttribute('y2', '195')
  downLine.setAttribute('stroke', '#d9d9d9')
  downLine.setAttribute('stroke-width', '2')
  downLine.setAttribute('stroke-dasharray', '6,4')
  legend.appendChild(downLine)

  const downLabel = document.createElementNS('http://www.w3.org/2000/svg', 'text')
  downLabel.setAttribute('x', '64')
  downLabel.setAttribute('y', '199')
  downLabel.setAttribute('font-size', '10')
  downLabel.setAttribute('fill', '#333')
  downLabel.textContent = '链路故障'
  legend.appendChild(downLabel)

  svg.appendChild(legend)
  container.appendChild(svg)
}

let resizeObserver: ResizeObserver | null = null

onMounted(() => {
  loadTopology()
  // 监听容器尺寸变化，自动重新渲染
  if (graphContainer.value) {
    resizeObserver = new ResizeObserver(() => {
      if (nodes.value.length) renderGraph()
    })
    resizeObserver.observe(graphContainer.value)
  }
})

onUnmounted(() => {
  resizeObserver?.disconnect()
  resizeObserver = null
})
</script>

<style scoped>
.topology-page {
  min-width: 0;
}

.topology-toolbar,
.runtime-status {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}

.toolbar-actions,
.toolbar-counts,
.runtime-status,
.preview-counts {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.file-input {
  display: none;
}

.runtime-status {
  justify-content: flex-start;
  min-height: 36px;
  padding: 8px 12px;
  border-left: 3px solid #409eff;
  background: #f5f7fa;
  color: #4b5563;
  font-size: 13px;
}

.graph-container {
  width: 100%;
  height: calc(100vh - 250px);
  min-height: 480px;
  border: 1px solid #dcdfe6;
  border-radius: 6px;
  background: #fafafa;
  position: relative;
  overflow: auto;
}

.empty-state {
  padding: 40px;
  text-align: center;
  color: #909399;
}

.import-preview {
  display: grid;
  gap: 16px;
}

.preview-counts {
  color: #4b5563;
}

.replacement-warning {
  color: #c45656;
  font-weight: 600;
}

@media (max-width: 720px) {
  .topology-toolbar {
    align-items: flex-start;
    flex-direction: column;
  }

  .toolbar-actions {
    width: 100%;
  }

  .graph-container {
    height: 68vh;
    min-height: 520px;
  }
}
</style>
