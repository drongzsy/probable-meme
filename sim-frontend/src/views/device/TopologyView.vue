<template>
  <div>
    <div style="margin-bottom: 16px; display: flex; gap: 16px; align-items: center">
      <el-button type="primary" @click="loadTopology" :loading="loading">刷新拓扑</el-button>
      <el-button type="success" @click="runDiscover" :loading="discovering">LLDP自动发现</el-button>
      <el-tag type="info">设备: {{ nodes.length }}</el-tag>
      <el-tag type="success">链路: {{ edges.length }}</el-tag>
      <el-tag v-if="discoverResult" type="warning">{{ discoverResult }}</el-tag>
    </div>
    <div ref="graphContainer" style="width: 100%; height: calc(100vh - 200px); border: 1px solid #eee; border-radius: 8px; background: #fafafa; position: relative; overflow: hidden"></div>
    <div v-if="!nodes.length && !loading" style="text-align: center; padding: 40px; color: #999">
      暂无拓扑数据，请先添加设备
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted, nextTick } from 'vue'
import { ElMessage } from 'element-plus/es/components/message/index'
import { getDevices, getTopologies, getTopologyLinks, discoverTopologyLinks } from '../../api/device'

const graphContainer = ref<HTMLElement>()
const nodes = ref<any[]>([])
const edges = ref<any[]>([])
const loading = ref(false)
const discovering = ref(false)
const discoverResult = ref('')
const topologyId = ref(0)

const loadTopology = async () => {
  loading.value = true
  try {
    const topologies: any = await getTopologies()
    if (!topologies || !topologies.length) return

    topologyId.value = topologies[0].id
    const [devices, links]: any[] = await Promise.all([
      getDevices({ topology_id: topologyId.value }),
      getTopologyLinks(topologyId.value)
    ])

    nodes.value = devices.map((d: any) => ({
      id: String(d.id),
      label: d.hostname,
      status: d.status,
      type: d.device_type,
      model: d.model || '',
      mgmt_ip: d.mgmt_ip,
      network_role: d.network_role
    }))

    edges.value = links.map((l: any) => ({
      source: String(l.source_device_id),
      target: String(l.target_device_id),
      source_interface: l.source_interface,
      target_interface: l.target_interface,
      link_type: l.link_type || 'physical',
      status: l.status,
      bandwidth: l.bandwidth || '',
      discovery_source: l.discovery_source || ''
    }))

    await nextTick()
    renderGraph()
  } catch {
    ElMessage.error('加载拓扑失败')
  } finally {
    loading.value = false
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
    const result: any = await discoverTopologyLinks(topologyId.value)
    discoverResult.value = `发现${result.discovered}条链路，导入${result.imported}条 (${result.ssh_success}台成功/${result.ssh_failed}台失败)`
    if (result.errors && result.errors.length) {
      ElMessage.warning(`部分设备发现失败: ${result.errors.length}个错误`)
    }
    await loadTopology()
    ElMessage.success(`LLDP发现完成: ${result.imported}条链路`)
  } catch (e: any) {
    ElMessage.error('LLDP发现失败: ' + (e.message || e))
  } finally {
    discovering.value = false
  }
}

// ==================== Hierarchical Layout ====================
// eNSP拓扑层次结构：骨干层 → 汇聚层 → 接入层 → 边缘层

interface LayoutNode {
  id: string
  label: string
  x: number
  y: number
  layer: number
  layerIndex: number
  layerSize: number
  [key: string]: any
}

// 设备层次映射（基于eNSP实际拓扑）
const DEVICE_LAYERS: Record<string, number> = {
  // 骨干层
  'BB-1': 0, 'BB-2': 0,
  // 汇聚层
  'PB-1': 1, 'PB-2': 1, 'C-1': 1, 'C-2': 1, 'S-1': 1,
  // 接入层
  'S-3': 2, 'S-5': 2, 'S-11': 2, 'S-12': 2, 'VPN_RR-1': 2, 'VPN_RR-2': 2,
  // 边缘层
  'A_MB_1': 3, 'A_MB_2': 3, 'B_MB_1': 3, 'B_MB_2': 3,
  'A-BRAS': 3, 'B-BRAS': 3, 'PC-1': 3, 'PC-2': 3,
}

// 层名称
const LAYER_NAMES = ['骨干层', '汇聚层', '接入层', '边缘层']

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
  graphNodes: any[],
  graphEdges: any[],
  width: number,
  height: number
): LayoutNode[] {
  const result: LayoutNode[] = []

  // 按层分组
  const layers: Record<number, any[]> = { 0: [], 1: [], 2: [], 3: [] }
  const unmatched: any[] = []

  graphNodes.forEach(n => {
    const layer = DEVICE_LAYERS[n.label]
    if (layer !== undefined) {
      layers[layer].push(n)
    } else {
      // 根据设备类型推断层次
      let inferredLayer = 4
      if (n.type === 'router') inferredLayer = 0
      else if (n.type === 'switch_l3') inferredLayer = 1
      else if (n.type === 'switch_l2') inferredLayer = 2
      else if (n.type === 'server') inferredLayer = 3
      else if (n.type === 'firewall') inferredLayer = 3

      if (!layers[inferredLayer]) layers[inferredLayer] = []
      layers[inferredLayer].push(n)
    }
  })

  // 未知设备放入第4层
  if (unmatched.length > 0) {
    layers[4] = unmatched
  }

  const totalLayers = Object.keys(layers).filter(k => layers[Number(k)].length > 0).length
  const layerSpacing = height / (totalLayers + 1)
  const nodeSpacing = 140
  const startY = layerSpacing

  // 层内排序（按名称字母序，但保持对称性）
  const layerOrder: Record<number, string[]> = {
    0: ['BB-1', 'BB-2'],
    1: ['PB-1', 'C-1', 'S-1', 'C-2', 'PB-2'],
    2: ['VPN_RR-1', 'S-3', 'S-5', 'S-11', 'S-12', 'VPN_RR-2'],
    3: ['A_MB_1', 'B_MB_1', 'A-BRAS', 'PC-1', 'PC-2', 'B-BRAS', 'B_MB_2', 'A_MB_2'],
  }

  Object.keys(layers).forEach(layerStr => {
    const layer = Number(layerStr)
    const layerNodes = layers[layer]
    if (layerNodes.length === 0) return

    const y = startY + layer * layerSpacing
    const order = layerOrder[layer]

    // 按预定义顺序排序
    const sorted = order
      ? order.map(name => layerNodes.find(n => n.label === name)).filter(Boolean)
      : [...layerNodes].sort((a, b) => a.label.localeCompare(b.label))

    const totalWidth = (sorted.length - 1) * nodeSpacing
    const startX = (width - totalWidth) / 2

    sorted.forEach((node, idx) => {
      result.push({
        ...node,
        x: startX + idx * nodeSpacing,
        y,
        layer,
        layerIndex: idx,
        layerSize: sorted.length,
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
  const height = container.clientHeight || 600

  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
  svg.setAttribute('width', '100%')
  svg.setAttribute('height', '100%')
  svg.setAttribute('viewBox', `0 0 ${width} ${height}`)
  svg.style.background = '#fafafa'

  // 计算层次布局
  const layoutNodes = computeHierarchicalLayout(nodes.value, edges.value, width, height)

  // 构建位置映射
  const nodePositions: Record<string, { x: number; y: number }> = {}
  layoutNodes.forEach(n => { nodePositions[n.id] = { x: n.x, y: n.y } })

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

  edges.value.forEach(edge => {
    const sourcePos = nodePositions[edge.source]
    const targetPos = nodePositions[edge.target]
    if (!sourcePos || !targetPos) return

    const line = document.createElementNS('http://www.w3.org/2000/svg', 'line')

    // 偏移端点到节点边界
    const dx = targetPos.x - sourcePos.x
    const dy = targetPos.y - sourcePos.y
    const dist = Math.sqrt(dx * dx + dy * dy)
    const nodeRadius = 28
    const offsetX = dist > 0 ? (dx / dist) * nodeRadius : 0
    const offsetY = dist > 0 ? (dy / dist) * nodeRadius : 0

    line.setAttribute('x1', String(sourcePos.x + offsetX))
    line.setAttribute('y1', String(sourcePos.y + offsetY))
    line.setAttribute('x2', String(targetPos.x - offsetX))
    line.setAttribute('y2', String(targetPos.y - offsetY))

    // 链路样式
    if (edge.status !== 'up') {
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

    // 接口标签（中点）
    const midX = (sourcePos.x + targetPos.x) / 2
    const midY = (sourcePos.y + targetPos.y) / 2

    const labelBg = document.createElementNS('http://www.w3.org/2000/svg', 'rect')
    const labelText = `${edge.source_interface}↔${edge.target_interface}`
    const labelWidth = labelText.length * 6 + 8
    labelBg.setAttribute('x', String(midX - labelWidth / 2))
    labelBg.setAttribute('y', String(midY - 8))
    labelBg.setAttribute('width', String(labelWidth))
    labelBg.setAttribute('height', '16')
    labelBg.setAttribute('fill', 'rgba(255,255,255,0.9)')
    labelBg.setAttribute('stroke', '#e8e8e8')
    labelBg.setAttribute('rx', '3')
    edgeGroup.appendChild(labelBg)

    const label = document.createElementNS('http://www.w3.org/2000/svg', 'text')
    label.setAttribute('x', String(midX))
    label.setAttribute('y', String(midY + 4))
    label.setAttribute('text-anchor', 'middle')
    label.setAttribute('font-size', '9')
    label.setAttribute('fill', '#666')
    label.textContent = labelText
    edgeGroup.appendChild(label)
  })
  svg.appendChild(edgeGroup)

  // ==================== 绘制设备节点 ====================
  const nodeGroup = document.createElementNS('http://www.w3.org/2000/svg', 'g')

  layoutNodes.forEach(node => {
    const pos = nodePositions[node.id]
    if (!pos) return

    const g = document.createElementNS('http://www.w3.org/2000/svg', 'g')
    g.setAttribute('cursor', 'pointer')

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

    nodeGroup.appendChild(g)
  })
  svg.appendChild(nodeGroup)

  // ==================== 图例 ====================
  const legend = document.createElementNS('http://www.w3.org/2000/svg', 'g')
  legend.setAttribute('transform', `translate(${width - 220}, 16)`)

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
