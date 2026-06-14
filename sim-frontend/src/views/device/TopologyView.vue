<template>
  <div>
    <div style="margin-bottom: 16px">
      <el-button type="primary" @click="loadTopology">刷新拓扑</el-button>
    </div>
    <div ref="graphContainer" style="width: 100%; height: calc(100vh - 200px); border: 1px solid #eee; border-radius: 8px"></div>
    <div v-if="!nodes.length" style="text-align: center; padding: 40px; color: #999">
      暂无拓扑数据，请先添加设备
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, nextTick } from 'vue'
import { getDevices } from '../../api/device'

const graphContainer = ref<HTMLElement>()
const nodes = ref<any[]>([])
const edges = ref<any[]>([])

const loadTopology = async () => {
  try {
    const devices: any = await getDevices()
    nodes.value = devices.map((d: any) => ({
      id: String(d.id),
      label: d.hostname,
      status: d.status,
      type: d.device_type,
      model: d.model || ''
    }))
    await nextTick()
    renderGraph()
  } catch {}
}

const renderGraph = () => {
  if (!graphContainer.value || !nodes.value.length) return

  // 简单SVG渲染（后续替换为AntV G6）
  const container = graphContainer.value
  container.innerHTML = ''

  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
  svg.setAttribute('width', '100%')
  svg.setAttribute('height', '100%')
  svg.style.background = '#fafafa'

  const colors: Record<string, string> = { online: '#52c41a', offline: '#d9d9d9', maintenance: '#faad14', unknown: '#d9d9d9' }

  nodes.value.forEach((node, i) => {
    const x = 100 + (i % 5) * 180
    const y = 100 + Math.floor(i / 5) * 150

    const g = document.createElementNS('http://www.w3.org/2000/svg', 'g')

    const rect = document.createElementNS('http://www.w3.org/2000/svg', 'rect')
    rect.setAttribute('x', String(x - 60))
    rect.setAttribute('y', String(y - 30))
    rect.setAttribute('width', '120')
    rect.setAttribute('height', '60')
    rect.setAttribute('rx', '8')
    rect.setAttribute('fill', colors[node.status] || '#d9d9d9')
    rect.setAttribute('stroke', '#333')
    rect.setAttribute('stroke-width', '1')
    g.appendChild(rect)

    const text = document.createElementNS('http://www.w3.org/2000/svg', 'text')
    text.setAttribute('x', String(x))
    text.setAttribute('y', String(y))
    text.setAttribute('text-anchor', 'middle')
    text.setAttribute('dominant-baseline', 'middle')
    text.setAttribute('font-size', '12')
    text.setAttribute('fill', '#333')
    text.textContent = node.label
    g.appendChild(text)

    svg.appendChild(g)
  })

  container.appendChild(svg)
}

onMounted(loadTopology)
</script>
