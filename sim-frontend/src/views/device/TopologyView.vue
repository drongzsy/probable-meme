<template>
  <div>
    <div style="margin-bottom: 16px; display: flex; gap: 16px; align-items: center">
      <el-button type="primary" @click="loadTopology">刷新拓扑</el-button>
      <el-tag type="info">设备: {{ nodes.length }}</el-tag>
      <el-tag type="success">链路: {{ edges.length }}</el-tag>
    </div>
    <div ref="graphContainer" style="width: 100%; height: calc(100vh - 200px); border: 1px solid #eee; border-radius: 8px; background: #fafafa"></div>
    <div v-if="!nodes.length" style="text-align: center; padding: 40px; color: #999">
      暂无拓扑数据，请先添加设备
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, nextTick } from 'vue'
import { getDevices, getTopologies, getTopologyLinks } from '../../api/device'

const graphContainer = ref<HTMLElement>()
const nodes = ref<any[]>([])
const edges = ref<any[]>([])

// 设备ID到索引的映射
const deviceIdToIndex = ref<Record<string, number>>({})

const loadTopology = async () => {
  try {
    // 获取拓扑列表（拦截器已返回response.data，无需再取.data）
    const topologies: any = await getTopologies()
    if (!topologies || !topologies.length) return

    // 获取第一个拓扑的设备和链路
    const topologyId = topologies[0].id
    const [devices, links]: any[] = await Promise.all([
      getDevices({ topology_id: topologyId }),
      getTopologyLinks(topologyId)
    ])

    // 构建设备节点（id统一转为字符串，确保与链路匹配）
    nodes.value = devices.map((d: any, i: number) => {
      deviceIdToIndex.value[d.id] = i
      return {
        id: String(d.id),
        label: d.hostname,
        status: d.status,
        type: d.device_type,
        model: d.model || '',
        mgmt_ip: d.mgmt_ip,
        network_role: d.network_role
      }
    })

    // 构建链路边（id统一转为字符串，确保与节点位置匹配）
    edges.value = links.map((l: any) => ({
      source: String(l.source_device_id),
      target: String(l.target_device_id),
      source_interface: l.source_interface,
      target_interface: l.target_interface,
      status: l.status,
      bandwidth: l.bandwidth || ''
    }))

    await nextTick()
    renderGraph()
  } catch (e) {
    console.error('加载拓扑失败:', e)
  }
}

const renderGraph = () => {
  if (!graphContainer.value || !nodes.value.length) {
    console.log('拓扑渲染跳过:', { container: !!graphContainer.value, nodeCount: nodes.value.length })
    return
  }

  const container = graphContainer.value
  container.innerHTML = ''

  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
  svg.setAttribute('width', '100%')
  svg.setAttribute('height', '100%')
  svg.setAttribute('viewBox', '0 0 1200 600')  // 固定viewBox确保可见
  svg.style.background = '#fafafa'

  const colors: Record<string, string> = {
    online: '#52c41a',
    offline: '#d9d9d9',
    maintenance: '#faad14',
    unknown: '#d9d9d9'
  }

  const roleColors: Record<string, string> = {
    core: '#ff4d4f',
    core_router: '#ff4d4f',
    distribution: '#fa8c16',
    backbone_router: '#fa8c16',
    provincial_router: '#fa8c16',
    edge: '#722ed1',
    external_router: '#722ed1',
    vpn_rr: '#722ed1',
    access: '#1890ff',
    bras: '#1890ff',
    management_switch: '#1890ff',
    business_switch: '#1890ff'
  }

  // 计算节点位置（分层布局 - 城域网架构）
  const width = container.clientWidth || 1200
  const height = container.clientHeight || 600
  const nodePositions: Record<string, { x: number; y: number }> = {}

  // 后端network_role → 前端拓扑层映射
  const roleToLayer: Record<string, string> = {
    backbone_router: 'core',       // BB-1, BB-2 → 核心层
    provincial_router: 'aggregation', // PB-1, PB-2 → 汇聚层
    external_router: 'edge',       // C-1, C-2 → 边缘层
    vpn_rr: 'edge',                // VPN_RR-1, VPN_RR-2 → 边缘层
    core_router: 'core',
    bras: 'access',                // A-BRAS, B-BRAS → 接入层
    management_switch: 'management', // S-1, S-3, S-5 → 管理侧(左列)
    business_switch: 'access'      // A_MB, B_MB → 接入层
  }

  // 管理侧设备名称（独立一列）
  const managementHostnames = ['S-1', 'S-3', 'S-5']

  // 按角色分层
  const layers: Record<string, any[]> = {
    core: [],
    aggregation: [],
    edge: [],
    access: [],
    management: []
  }

  nodes.value.forEach(node => {
    // 管理侧设备按hostname识别
    if (managementHostnames.includes(node.label)) {
      layers.management.push(node)
      return
    }
    const role = node.network_role || 'access'
    const layer = roleToLayer[role] || 'access'
    layers[layer].push(node)
  })

  // 每层Y坐标
  const layerY: Record<string, number> = {
    core: height * 0.12,
    aggregation: height * 0.35,
    edge: height * 0.58,
    access: height * 0.82,
    management: height * 0.5
  }

  // 主区域宽度（排除左侧管理列）
  const mainWidth = width * 0.88
  const mainOffset = width * 0.12
  const mgmtX = width * 0.05

  // 布局主区域各层
  ;(['core', 'aggregation', 'edge', 'access'] as const).forEach(layer => {
    const layerNodes = layers[layer]
    if (!layerNodes.length) return
    const y = layerY[layer]
    const spacing = mainWidth / (layerNodes.length + 1)
    layerNodes.forEach((node: any, i: number) => {
      nodePositions[node.id] = { x: mainOffset + spacing * (i + 1), y }
    })
  })

  // 布局管理侧（左列）
  if (layers.management.length) {
    const y = layerY.management
    const spacing = height * 0.7 / (layers.management.length + 1)
    layers.management.forEach((node: any, i: number) => {
      nodePositions[node.id] = { x: mgmtX, y: y - height * 0.35 + spacing * (i + 1) }
    })
  }

  // 绘制链路（先画线，再画节点）
  edges.value.forEach(edge => {
    const sourcePos = nodePositions[edge.source]
    const targetPos = nodePositions[edge.target]
    if (!sourcePos || !targetPos) return

    const line = document.createElementNS('http://www.w3.org/2000/svg', 'line')
    line.setAttribute('x1', String(sourcePos.x))
    line.setAttribute('y1', String(sourcePos.y))
    line.setAttribute('x2', String(targetPos.x))
    line.setAttribute('y2', String(targetPos.y))
    line.setAttribute('stroke', edge.status === 'up' ? '#52c41a' : '#d9d9d9')
    line.setAttribute('stroke-width', '2')
    if (edge.status !== 'up') {
      line.setAttribute('stroke-dasharray', '5,5')
    }
    svg.appendChild(line)

    // 链路标签
    const midX = (sourcePos.x + targetPos.x) / 2
    const midY = (sourcePos.y + targetPos.y) / 2
    const label = document.createElementNS('http://www.w3.org/2000/svg', 'text')
    label.setAttribute('x', String(midX))
    label.setAttribute('y', String(midY - 8))
    label.setAttribute('text-anchor', 'middle')
    label.setAttribute('font-size', '9')
    label.setAttribute('fill', '#999')
    label.textContent = edge.bandwidth || ''
    svg.appendChild(label)
  })

  // 绘制节点
  nodes.value.forEach(node => {
    const pos = nodePositions[node.id]
    if (!pos) return

    const g = document.createElementNS('http://www.w3.org/2000/svg', 'g')

    // 节点背景
    const rect = document.createElementNS('http://www.w3.org/2000/svg', 'rect')
    rect.setAttribute('x', String(pos.x - 55))
    rect.setAttribute('y', String(pos.y - 25))
    rect.setAttribute('width', '110')
    rect.setAttribute('height', '50')
    rect.setAttribute('rx', '8')
    rect.setAttribute('fill', colors[node.status] || '#d9d9d9')
    rect.setAttribute('stroke', roleColors[node.network_role] || '#333')
    rect.setAttribute('stroke-width', '2')
    g.appendChild(rect)

    // 设备名称
    const text = document.createElementNS('http://www.w3.org/2000/svg', 'text')
    text.setAttribute('x', String(pos.x))
    text.setAttribute('y', String(pos.y - 5))
    text.setAttribute('text-anchor', 'middle')
    text.setAttribute('dominant-baseline', 'middle')
    text.setAttribute('font-size', '12')
    text.setAttribute('font-weight', 'bold')
    text.setAttribute('fill', '#333')
    text.textContent = node.label
    g.appendChild(text)

    // IP地址
    const ipText = document.createElementNS('http://www.w3.org/2000/svg', 'text')
    ipText.setAttribute('x', String(pos.x))
    ipText.setAttribute('y', String(pos.y + 12))
    ipText.setAttribute('text-anchor', 'middle')
    ipText.setAttribute('font-size', '9')
    ipText.setAttribute('fill', '#666')
    ipText.textContent = node.mgmt_ip
    g.appendChild(ipText)

    svg.appendChild(g)
  })

  // 图例
  const legend = document.createElementNS('http://www.w3.org/2000/svg', 'g')
  legend.setAttribute('transform', 'translate(20, 20)')

  const legendBg = document.createElementNS('http://www.w3.org/2000/svg', 'rect')
  legendBg.setAttribute('width', '180')
  legendBg.setAttribute('height', '140')
  legendBg.setAttribute('fill', 'white')
  legendBg.setAttribute('stroke', '#eee')
  legendBg.setAttribute('rx', '4')
  legend.appendChild(legendBg)

  const legendTitle = document.createElementNS('http://www.w3.org/2000/svg', 'text')
  legendTitle.setAttribute('x', '10')
  legendTitle.setAttribute('y', '20')
  legendTitle.setAttribute('font-size', '12')
  legendTitle.setAttribute('font-weight', 'bold')
  legendTitle.textContent = '图例'
  legend.appendChild(legendTitle)

  const legendItems = [
    { color: '#ff4d4f', label: '核心层' },
    { color: '#fa8c16', label: '汇聚层' },
    { color: '#722ed1', label: '边缘层' },
    { color: '#1890ff', label: '接入层' },
    { color: '#52c41a', label: '管理侧' }
  ]

  legendItems.forEach((item, i) => {
    const rect = document.createElementNS('http://www.w3.org/2000/svg', 'rect')
    rect.setAttribute('x', '10')
    rect.setAttribute('y', String(35 + i * 20))
    rect.setAttribute('width', '12')
    rect.setAttribute('height', '12')
    rect.setAttribute('fill', item.color)
    rect.setAttribute('rx', '2')
    legend.appendChild(rect)

    const text = document.createElementNS('http://www.w3.org/2000/svg', 'text')
    text.setAttribute('x', '28')
    text.setAttribute('y', String(45 + i * 20))
    text.setAttribute('font-size', '11')
    text.textContent = item.label
    legend.appendChild(text)
  })

  svg.appendChild(legend)
  container.appendChild(svg)
}

onMounted(loadTopology)
</script>
