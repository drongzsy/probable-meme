<template>
  <div>
    <div style="margin-bottom: 16px; display: flex; gap: 16px; align-items: center">
      <el-select v-model="selectedDeviceId" placeholder="选择设备" style="width: 300px">
        <el-option v-for="d in devices" :key="d.id" :label="`${d.hostname} (${d.mgmt_ip})`" :value="d.id" />
      </el-select>
      <el-button type="primary" :disabled="!selectedDeviceId" @click="connect">连接</el-button>
      <el-button type="danger" :disabled="!connected" @click="disconnect">断开</el-button>
      <el-tag v-if="connected" type="success">已连接</el-tag>
      <el-tag v-else type="info">未连接</el-tag>
    </div>
    <div ref="terminalEl" style="width: 100%; height: calc(100vh - 220px); background: #1e1e1e; border-radius: 8px; padding: 8px"></div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount } from 'vue'
import { useRoute } from 'vue-router'
import { getDevices } from '../../api/device'

const route = useRoute()
const devices = ref<any[]>([])
const selectedDeviceId = ref<number | null>(null)
const connected = ref(false)
const terminalEl = ref<HTMLElement>()
let ws: WebSocket | null = null

const loadDevices = async () => {
  try {
    devices.value = await getDevices() as any
    const deviceId = route.params.deviceId
    if (deviceId) {
      selectedDeviceId.value = Number(deviceId)
      connect()
    }
  } catch {}
}

const connect = () => {
  if (!selectedDeviceId.value) return
  const token = localStorage.getItem('token')
  const protocol = window.location.protocol === 'https:' ? 'wss' : 'ws'
  const host = window.location.host
  ws = new WebSocket(`${protocol}://${host}/api/v1/ws/ssh/${selectedDeviceId.value}?token=${token}`)

  ws.onopen = () => {
    connected.value = true
    appendToTerminal('已连接到设备\n')
  }

  ws.onmessage = (event) => {
    try {
      const msg = JSON.parse(event.data)
      if (msg.type === 'output') {
        appendToTerminal(msg.data)
      } else if (msg.type === 'error') {
        appendToTerminal(`\x1b[31m${msg.message}\x1b[0m\n`)
      }
    } catch {}
  }

  ws.onclose = () => {
    connected.value = false
    appendToTerminal('\n连接已断开\n')
  }

  ws.onerror = () => {
    connected.value = false
    appendToTerminal('\x1b[31m连接错误\x1b[0m\n')
  }

  // 键盘输入
  document.addEventListener('keydown', handleKeyDown)
}

const disconnect = () => {
  if (ws) {
    ws.close()
    ws = null
  }
  document.removeEventListener('keydown', handleKeyDown)
}

const handleKeyDown = (e: KeyboardEvent) => {
  if (!ws || !connected.value) return

  // Ctrl+C: 选中文本时复制，未选中时发送中断信号
  if (e.ctrlKey && e.key.toLowerCase() === 'c') {
    const selection = window.getSelection()
    if (selection && selection.toString().length > 0) {
      // 有选中文本，让浏览器处理复制
      return
    }
    // 无选中文本，发送终端中断信号
    e.preventDefault()
    ws.send(JSON.stringify({ type: 'input', data: '\x03' }))
    return
  }

  // Ctrl+V: 从剪贴板粘贴
  if (e.ctrlKey && e.key.toLowerCase() === 'v') {
    e.preventDefault()
    navigator.clipboard.readText().then(text => {
      if (text && ws) {
        ws.send(JSON.stringify({ type: 'input', data: text }))
      }
    }).catch(() => {})
    return
  }

  // 其他Ctrl组合键：发送终端控制字符
  if (e.ctrlKey && !e.altKey && !e.metaKey) {
    const ctrlMap: Record<string, string> = {
      d: '\x04', z: '\x1a', l: '\x0c',
      a: '\x01', e: '\x05', k: '\x0b', u: '\x15',
      w: '\x17', r: '\x12', t: '\x14', s: '\x13',
      o: '\x0f', p: '\x10', n: '\x0e', b: '\x02',
      f: '\x06', h: '\x08', j: '\x0a', m: '\x0d',
      x: '\x18', y: '\x19'
    }
    const code = ctrlMap[e.key.toLowerCase()]
    if (code) {
      e.preventDefault()
      ws.send(JSON.stringify({ type: 'input', data: code }))
    }
    return
  }

  // 忽略Alt/Meta组合键
  if (e.altKey || e.metaKey) return

  e.preventDefault()
  let data = ''
  if (e.key === 'Enter') data = '\r'
  else if (e.key === 'Backspace') data = '\x7f'
  else if (e.key === 'Tab') data = '\t'
  else if (e.key === 'Escape') data = '\x1b'
  else if (e.key === 'ArrowUp') data = '\x1b[A'
  else if (e.key === 'ArrowDown') data = '\x1b[B'
  else if (e.key === 'ArrowRight') data = '\x1b[C'
  else if (e.key === 'ArrowLeft') data = '\x1b[D'
  else if (e.key === 'Home') data = '\x1b[H'
  else if (e.key === 'End') data = '\x1b[F'
  else if (e.key === 'Delete') data = '\x1b[3~'
  else if (e.key.length === 1) data = e.key

  if (data) {
    ws.send(JSON.stringify({ type: 'input', data }))
  }
}

const appendToTerminal = (text: string) => {
  if (!terminalEl.value) return
  const pre = terminalEl.value.querySelector('pre') || document.createElement('pre')
  if (!terminalEl.value.querySelector('pre')) {
    pre.style.color = '#0f0'
    pre.style.fontFamily = 'monospace'
    pre.style.fontSize = '14px'
    pre.style.margin = '0'
    pre.style.whiteSpace = 'pre-wrap'
    pre.style.wordBreak = 'break-all'
    terminalEl.value.appendChild(pre)
  }
  pre.textContent += text
  pre.scrollTop = pre.scrollHeight
}

onMounted(loadDevices)
onBeforeUnmount(() => { disconnect() })
</script>
