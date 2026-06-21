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
import { ref, onMounted, nextTick } from 'vue'
import { ElMessage } from 'element-plus'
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
  } catch (e) {
    console.error('加载拓扑失败:', e)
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
      console.warn('发现错误:', result.errors)
    }
    // Reload topology after discovery
    await loadTopology()
    ElMessage.success(`LLDP发现完成: ${result.imported}条链路`)
  } catch (e: any) {
    ElMessage.error('LLDP发现失败: ' + (e.message || e))
  } finally {
    discovering.value = false
  }
}

// ==================== Force-directed layout ====================

interface ForceNode {
  id: string
  label: string
  x: number
  y: number
  vx: number
  vy: number
  fx: number | null
  fy: number | null
  degree: number
  [key: string]: any
}

interface ForceEdge {
  source: string
  target: string
  [key: string]: any
}

function computeForceLayout(
  graphNodes: ForceNode[],
  graphEdges: ForceEdge[],
  width: number,
  height: number,
  iterations: number = 500
): void {
  const n = graphNodes.length
  if (n === 0) return

  // Build adjacency
  const adj: Record<string, string[]> = {}
  graphNodes.forEach(nd => { adj[nd.id] = [] })
  graphEdges.forEach(e => {
    if (adj[e.source]) adj[e.source].push(e.target)
    if (adj[e.target]) adj[e.target].push(e.source)
  })

  // Assign degree
  graphNodes.forEach(nd => { nd.degree = adj[nd.id]?.length || 0 })

  // Initial positions: use BFS layering from highest-degree node as seed
  const centerX = width / 2
  const centerY = height / 2
  const radius = Math.min(width, height) * 0.35

  // BFS to assign initial layers
  const visited = new Set<string>()
  const queue: { id: string; layer: number }[] = []
  const layerMap: Record<string, number> = {}

  // Start from highest degree node
  const sorted = [...graphNodes].sort((a, b) => b.degree - a.degree)
  const seed = sorted[0]
  queue.push({ id: seed.id, layer: 0 })
  visited.add(seed.id)
  layerMap[seed.id] = 0

  while (queue.length > 0) {
    const { id, layer } = queue.shift()!
    for (const nid of (adj[id] || [])) {
      if (!visited.has(nid)) {
        visited.add(nid)
        layerMap[nid] = layer + 1
        queue.push({ id: nid, layer: layer + 1 })
      }
    }
  }

  // Assign initial positions based on layer (concentric circles)
  const maxLayer = Math.max(...Object.values(layerMap), 1)
  graphNodes.forEach(nd => {
    const layer = layerMap[nd.id] ?? maxLayer
    const angle = (graphNodes.filter(n => (layerMap[n.id] ?? maxLayer) === layer).indexOf(nd))
    const layerNodes = graphNodes.filter(n => (layerMap[n.id] ?? maxLayer) === layer)
    const idx = layerNodes.indexOf(nd)
    const count = layerNodes.length
    const r = (radius * (layer + 1)) / (maxLayer + 1)
    const theta = (2 * Math.PI * idx) / count
    nd.x = centerX + r * Math.cos(theta)
    nd.y = centerY + r * Math.sin(theta)
    nd.vx = 0
    nd.vy = 0
    nd.fx = null
    nd.fy = null
  })

  // Force simulation parameters
  const k = Math.sqrt((width * height) / n)  // optimal distance
  const repulsionForce = k * k * 2.0
  const attractionForce = 0.005
  const gravity = 0.02
  const damping = 0.9
  const maxDisplacement = 80

  for (let iter = 0; iter < iterations; iter++) {
    const temp = 1 - iter / iterations  // simulated annealing temperature

    // Repulsion between all pairs
    for (let i = 0; i < n; i++) {
      for (let j = i + 1; j < n; j++) {
        const ni = graphNodes[i]
        const nj = graphNodes[j]
        let dx = ni.x - nj.x
        let dy = ni.y - nj.y
        let dist = Math.sqrt(dx * dx + dy * dy)
        if (dist < 1) dist = 1

        const force = repulsionForce / (dist * dist)
        const fx = (dx / dist) * force * temp
        const fy = (dy / dist) * force * temp

        ni.vx += fx
        ni.vy += fy
        nj.vx -= fx
        nj.vy -= fy
      }
    }

    // Attraction along edges
    const nodeMap: Record<string, ForceNode> = {}
    graphNodes.forEach(nd => { nodeMap[nd.id] = nd })

    graphEdges.forEach(e => {
      const src = nodeMap[e.source]
      const tgt = nodeMap[e.target]
      if (!src || !tgt) return

      let dx = tgt.x - src.x
      let dy = tgt.y - src.y
      let dist = Math.sqrt(dx * dx + dy * dy)
      if (dist < 1) dist = 1

      const force = attractionForce * dist
      const fx = (dx / dist) * force
      const fy = (dy / dist) * force

      src.vx += fx
      src.vy += fy
      tgt.vx -= fx
      tgt.vy -= fy
    })

    // Gravity toward center
    graphNodes.forEach(nd => {
      nd.vx += (centerX - nd.x) * gravity * temp
      nd.vy += (centerY - nd.y) * gravity * temp
    })

    // Apply velocities with damping and limits
    graphNodes.forEach(nd => {
      if (nd.fx !== null) { nd.x = nd.fx; nd.vx = 0 }
      if (nd.fy !== null) { nd.y = nd.fy; nd.vy = 0 }

      nd.vx *= damping
      nd.vy *= damping

      // Clamp displacement
      let disp = Math.sqrt(nd.vx * nd.vx + nd.vy * nd.vy)
      if (disp > maxDisplacement * temp) {
        nd.vx = (nd.vx / disp) * maxDisplacement * temp
        nd.vy = (nd.vy / disp) * maxDisplacement * temp
      }

      nd.x += nd.vx
      nd.y += nd.vy

      // Keep within bounds with padding
      const pad = 60
      nd.x = Math.max(pad, Math.min(width - pad, nd.x))
      nd.y = Math.max(pad, Math.min(height - pad, nd.y))
    })
  }
}

const renderGraph = () => {
  console.log("[Topo] renderGraph START")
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

  const colors: Record<string, string> = {
    online: '#52c41a',
    offline: '#d9d9d9',
    maintenance: '#faad14',
    unknown: '#d9d9d9'
  }

  // Build force graph - 使用确定性初始位置（基于设备ID的伪随机）
  const seededRandom = (seed: number) => {
    const x = Math.sin(seed * 9301 + 49297) * 49297
    return x - Math.floor(x)
  }
  const forceNodes: ForceNode[] = nodes.value.map((n, idx) => ({
    ...n,
    x: width / 2 + (seededRandom(parseInt(n.id) * 17 + 31) - 0.5) * width * 0.7,
    y: height / 2 + (seededRandom(parseInt(n.id) * 23 + 47) - 0.5) * height * 0.7,
    vx: 0,
    vy: 0,
    fx: null,
    fy: null,
    degree: 0
  }))

  const forceEdges: ForceEdge[] = edges.value.map(e => ({
    source: e.source,
    target: e.target,
    ...e
  }))

  // Run force-directed layout
  computeForceLayout(forceNodes, forceEdges, width, height, 300)

  // Build position map
  const nodePositions: Record<string, { x: number; y: number }> = {}
  forceNodes.forEach(n => { nodePositions[n.id] = { x: n.x, y: n.y } })

  // Define a defs section for arrow markers (optional)
  const defs = document.createElementNS('http://www.w3.org/2000/svg', 'defs')

  // Arrow marker for business links
  const markerBiz = document.createElementNS('http://www.w3.org/2000/svg', 'marker')
  markerBiz.setAttribute('id', 'arrow-biz')
  markerBiz.setAttribute('markerWidth', '6')
  markerBiz.setAttribute('markerHeight', '6')
  markerBiz.setAttribute('refX', '6')
  markerBiz.setAttribute('refY', '3')
  markerBiz.setAttribute('orient', 'auto')
  const pathBiz = document.createElementNS('http://www.w3.org/2000/svg', 'path')
  pathBiz.setAttribute('d', 'M0,0 L6,3 L0,6 Z')
  pathBiz.setAttribute('fill', '#52c41a')
  markerBiz.appendChild(pathBiz)
  defs.appendChild(markerBiz)
  svg.appendChild(defs)

  console.log('[Topo] nodePositions keys:', Object.keys(nodePositions).length)
  console.log('[Topo] edges count:', edges.value.length)
  if (edges.value.length > 0) {
    console.log('[Topo] first edge:', edges.value[0])
    console.log('[Topo] source pos:', nodePositions[edges.value[0].source])
    console.log('[Topo] target pos:', nodePositions[edges.value[0].target])
  }

  // Draw edges
  let drawnEdges = 0
  edges.value.forEach(edge => {
    const sourcePos = nodePositions[edge.source]
    const targetPos = nodePositions[edge.target]
    if (!sourcePos || !targetPos) {
      console.warn('[Topo] Edge skipped - missing position:', edge.source, edge.target)
      return
    }

    const line = document.createElementNS('http://www.w3.org/2000/svg', 'line')

    // Offset endpoints to node boundary
    const dx = targetPos.x - sourcePos.x
    const dy = targetPos.y - sourcePos.y
    const dist = Math.sqrt(dx * dx + dy * dy)
    const nodeRadius = 30
    const offsetX = dist > 0 ? (dx / dist) * nodeRadius : 0
    const offsetY = dist > 0 ? (dy / dist) * nodeRadius : 0

    line.setAttribute('x1', String(sourcePos.x + offsetX))
    line.setAttribute('y1', String(sourcePos.y + offsetY))
    line.setAttribute('x2', String(targetPos.x - offsetX))
    line.setAttribute('y2', String(targetPos.y - offsetY))

    // Style by link_type
    if (edge.link_type === 'management') {
      line.setAttribute('stroke', '#aaaaaa')
      line.setAttribute('stroke-dasharray', '6,4')
      line.setAttribute('stroke-width', '1.5')
    } else {
      // business link
      line.setAttribute('stroke', '#1890ff')
      line.setAttribute('stroke-width', '3')
    }

    if (edge.status !== 'up') {
      line.setAttribute('stroke', '#d9d9d9')
      line.setAttribute('stroke-dasharray', '4,4')
    }

    svg.appendChild(line)

    // Link label (interfaces) - only show on hover via tooltip, show small label at midpoint
    const midX = (sourcePos.x + targetPos.x) / 2
    const midY = (sourcePos.y + targetPos.y) / 2
    const labelText = `${edge.source_interface}↔${edge.target_interface}`
    const label = document.createElementNS('http://www.w3.org/2000/svg', 'title')
    label.textContent = labelText

    // Small dot at midpoint for hover target
    const hoverDot = document.createElementNS('http://www.w3.org/2000/svg', 'circle')
    hoverDot.setAttribute('cx', String(midX))
    hoverDot.setAttribute('cy', String(midY))
    hoverDot.setAttribute('r', '4')
    hoverDot.setAttribute('fill', 'transparent')
    hoverDot.setAttribute('cursor', 'pointer')
    hoverDot.appendChild(label)
    svg.appendChild(hoverDot)
    drawnEdges++
  })
  console.log('[Topo] drawnEdges:', drawnEdges)
  console.log('[Topo] SVG viewBox:', svg.getAttribute('viewBox'))
  console.log('[Topo] container size:', width, 'x', height)

  // 调试：画一条红色对角线确认SVG可见
  const debugLine = document.createElementNS('http://www.w3.org/2000/svg', 'line')
  debugLine.setAttribute('x1', '10')
  debugLine.setAttribute('y1', '10')
  debugLine.setAttribute('x2', String(width - 10))
  debugLine.setAttribute('y2', String(height - 10))
  debugLine.setAttribute('stroke', 'red')
  debugLine.setAttribute('stroke-width', '3')
  svg.appendChild(debugLine)

  // Draw nodes
  forceNodes.forEach(node => {
    const pos = nodePositions[node.id]
    if (!pos) return

    const g = document.createElementNS('http://www.w3.org/2000/svg', 'g')
    g.setAttribute('cursor', 'pointer')

    // Circle background based on status
    const circle = document.createElementNS('http://www.w3.org/2000/svg', 'circle')
    circle.setAttribute('cx', String(pos.x))
    circle.setAttribute('cy', String(pos.y))
    circle.setAttribute('r', '26')
    circle.setAttribute('fill', colors[node.status] || '#d9d9d9')
    circle.setAttribute('stroke', '#333')
    circle.setAttribute('stroke-width', '2')
    g.appendChild(circle)

    // Device icon (small router symbol)
    const iconText = document.createElementNS('http://www.w3.org/2000/svg', 'text')
    iconText.setAttribute('x', String(pos.x))
    iconText.setAttribute('y', String(pos.y + 2))
    iconText.setAttribute('text-anchor', 'middle')
    iconText.setAttribute('dominant-baseline', 'middle')
    iconText.setAttribute('font-size', '16')
    iconText.setAttribute('font-weight', 'bold')
    iconText.setAttribute('fill', '#fff')
    iconText.textContent = node.label.length <= 4 ? node.label : node.label.substring(0, 3) + '…'
    g.appendChild(iconText)

    // Hostname label below
    const text = document.createElementNS('http://www.w3.org/2000/svg', 'text')
    text.setAttribute('x', String(pos.x))
    text.setAttribute('y', String(pos.y + 40))
    text.setAttribute('text-anchor', 'middle')
    text.setAttribute('font-size', '11')
    text.setAttribute('font-weight', 'bold')
    text.setAttribute('fill', '#333')
    text.textContent = node.label
    g.appendChild(text)

    // IP address
    const ipText = document.createElementNS('http://www.w3.org/2000/svg', 'text')
    ipText.setAttribute('x', String(pos.x))
    ipText.setAttribute('y', String(pos.y + 52))
    ipText.setAttribute('text-anchor', 'middle')
    ipText.setAttribute('font-size', '9')
    ipText.setAttribute('fill', '#999')
    ipText.textContent = node.mgmt_ip
    g.appendChild(ipText)

    // Tooltip
    const title = document.createElementNS('http://www.w3.org/2000/svg', 'title')
    title.textContent = `${node.label}\n${node.mgmt_ip}\n类型: ${node.type}\n角色: ${node.network_role}\n状态: ${node.status}\n度: ${node.degree}`
    g.appendChild(title)

    svg.appendChild(g)
  })

  // ==================== Legend ====================
  const legend = document.createElementNS('http://www.w3.org/2000/svg', 'g')
  legend.setAttribute('transform', 'translate(16, 16)')

  const legendBg = document.createElementNS('http://www.w3.org/2000/svg', 'rect')
  legendBg.setAttribute('x', '0')
  legendBg.setAttribute('y', '0')
  legendBg.setAttribute('width', '200')
  legendBg.setAttribute('height', '190')
  legendBg.setAttribute('fill', 'rgba(255,255,255,0.92)')
  legendBg.setAttribute('stroke', '#ddd')
  legendBg.setAttribute('rx', '6')
  legend.appendChild(legendBg)

  // Title
  const legendTitle = document.createElementNS('http://www.w3.org/2000/svg', 'text')
  legendTitle.setAttribute('x', '12')
  legendTitle.setAttribute('y', '22')
  legendTitle.setAttribute('font-size', '13')
  legendTitle.setAttribute('font-weight', 'bold')
  legendTitle.setAttribute('fill', '#333')
  legendTitle.textContent = '图例'
  legend.appendChild(legendTitle)

  // Device status legend
  const statusItems = [
    { color: '#52c41a', label: '在线' },
    { color: '#d9d9d9', label: '离线' },
    { color: '#faad14', label: '维护中' },
    { color: '#d9d9d9', label: '未知' }
  ]

  const statusTitle = document.createElementNS('http://www.w3.org/2000/svg', 'text')
  statusTitle.setAttribute('x', '12')
  statusTitle.setAttribute('y', '44')
  statusTitle.setAttribute('font-size', '11')
  statusTitle.setAttribute('fill', '#666')
  statusTitle.textContent = '设备状态:'
  legend.appendChild(statusTitle)

  statusItems.forEach((item, i) => {
    const cx = 20 + i * 48
    const circle = document.createElementNS('http://www.w3.org/2000/svg', 'circle')
    circle.setAttribute('cx', String(cx))
    circle.setAttribute('cy', '60')
    circle.setAttribute('r', '6')
    circle.setAttribute('fill', item.color)
    circle.setAttribute('stroke', '#333')
    circle.setAttribute('stroke-width', '1')
    legend.appendChild(circle)

    const text = document.createElementNS('http://www.w3.org/2000/svg', 'text')
    text.setAttribute('x', String(cx + 10))
    text.setAttribute('y', '64')
    text.setAttribute('font-size', '9')
    text.setAttribute('fill', '#666')
    text.textContent = item.label
    legend.appendChild(text)
  })

  // Link type legend
  const linkTitle = document.createElementNS('http://www.w3.org/2000/svg', 'text')
  linkTitle.setAttribute('x', '12')
  linkTitle.setAttribute('y', '90')
  linkTitle.setAttribute('font-size', '11')
  linkTitle.setAttribute('fill', '#666')
  linkTitle.textContent = '链路类型:'
  legend.appendChild(linkTitle)

  // Business link (solid green)
  const bizLine = document.createElementNS('http://www.w3.org/2000/svg', 'line')
  bizLine.setAttribute('x1', '16')
  bizLine.setAttribute('y1', '108')
  bizLine.setAttribute('x2', '56')
  bizLine.setAttribute('y2', '108')
  bizLine.setAttribute('stroke', '#52c41a')
  bizLine.setAttribute('stroke-width', '2.5')
  legend.appendChild(bizLine)

  const bizLabel = document.createElementNS('http://www.w3.org/2000/svg', 'text')
  bizLabel.setAttribute('x', '64')
  bizLabel.setAttribute('y', '112')
  bizLabel.setAttribute('font-size', '11')
  bizLabel.setAttribute('fill', '#333')
  bizLabel.textContent = '业务链路 (实线)'
  legend.appendChild(bizLabel)

  // Management link (dashed gray)
  const mgmtLine = document.createElementNS('http://www.w3.org/2000/svg', 'line')
  mgmtLine.setAttribute('x1', '16')
  mgmtLine.setAttribute('y1', '130')
  mgmtLine.setAttribute('x2', '56')
  mgmtLine.setAttribute('y2', '130')
  mgmtLine.setAttribute('stroke', '#aaaaaa')
  mgmtLine.setAttribute('stroke-width', '1.5')
  mgmtLine.setAttribute('stroke-dasharray', '6,4')
  legend.appendChild(mgmtLine)

  const mgmtLabel = document.createElementNS('http://www.w3.org/2000/svg', 'text')
  mgmtLabel.setAttribute('x', '64')
  mgmtLabel.setAttribute('y', '134')
  mgmtLabel.setAttribute('font-size', '11')
  mgmtLabel.setAttribute('fill', '#333')
  mgmtLabel.textContent = '管理链路 (虚线)'
  legend.appendChild(mgmtLabel)

  // Down link (dashed gray)
  const downLine = document.createElementNS('http://www.w3.org/2000/svg', 'line')
  downLine.setAttribute('x1', '16')
  downLine.setAttribute('y1', '152')
  downLine.setAttribute('x2', '56')
  downLine.setAttribute('y2', '152')
  downLine.setAttribute('stroke', '#d9d9d9')
  downLine.setAttribute('stroke-width', '2')
  downLine.setAttribute('stroke-dasharray', '4,4')
  legend.appendChild(downLine)

  const downLabel = document.createElementNS('http://www.w3.org/2000/svg', 'text')
  downLabel.setAttribute('x', '64')
  downLabel.setAttribute('y', '156')
  downLabel.setAttribute('font-size', '11')
  downLabel.setAttribute('fill', '#333')
  downLabel.textContent = '链路故障'
  legend.appendChild(downLabel)

  // Discovery source
  const discLabel = document.createElementNS('http://www.w3.org/2000/svg', 'text')
  discLabel.setAttribute('x', '12')
  discLabel.setAttribute('y', '178')
  discLabel.setAttribute('font-size', '10')
  discLabel.setAttribute('fill', '#999')
  discLabel.textContent = `发现源: LLDP | 节点: ${nodes.value.length} | 链路: ${edges.value.length}`
  legend.appendChild(discLabel)

  svg.appendChild(legend)
console.log("[Topo] Appending SVG to container");
  container.appendChild(svg)
}

onMounted(loadTopology)
</script>
