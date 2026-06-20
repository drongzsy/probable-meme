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
    <div ref="terminalEl" style="width: 100%; height: calc(100vh - 220px); border-radius: 8px; overflow: hidden"></div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { useRoute } from 'vue-router'
import { getDevices } from '../../api/device'
import { Terminal } from 'xterm'
import { FitAddon } from 'xterm-addon-fit'
import 'xterm/css/xterm.css'

const route = useRoute()
const devices = ref<any[]>([])
const selectedDeviceId = ref<number | null>(null)
const connected = ref(false)
const terminalEl = ref<HTMLElement>()
let ws: WebSocket | null = null
let terminal: Terminal | null = null
let fitAddon: FitAddon | null = null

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

const initTerminal = () => {
  if (!terminalEl.value) return
  terminalEl.value.innerHTML = ''

  terminal = new Terminal({
    theme: {
      background: '#1e1e1e',
      foreground: '#0f0',
      cursor: '#0f0',
      cursorAccent: '#1e1e1e'
    },
    fontFamily: 'monospace',
    fontSize: 14,
    cursorBlink: true,
    scrollback: 10000,
    convertEol: true
  })

  fitAddon = new FitAddon()
  terminal.loadAddon(fitAddon)
  terminal.open(terminalEl.value)
  fitAddon.fit()

  // 监听窗口大小变化
  const resizeObserver = new ResizeObserver(() => {
    if (fitAddon && terminal) {
      fitAddon.fit()
      // 通知后端终端大小变化
      if (ws && connected.value) {
        ws.send(JSON.stringify({
          type: 'resize',
          cols: terminal.cols,
          rows: terminal.rows
        }))
      }
    }
  })
  resizeObserver.observe(terminalEl.value)

  // 终端输入 → WebSocket
  terminal.onData((data: string) => {
    if (ws && connected.value) {
      ws.send(JSON.stringify({ type: 'input', data }))
    }
  })
}

const connect = () => {
  if (!selectedDeviceId.value) return

  // 初始化终端
  if (!terminal) {
    initTerminal()
  }

  const token = localStorage.getItem('token')
  console.log('[WebSSH] Token:', token ? token.substring(0, 20) + '...' : 'MISSING')
  // WebSSH直接连接后端8000端口（绕过Vite代理，避免WebSocket转发问题）
  const wsProtocol = window.location.protocol === 'https:' ? 'wss' : 'ws'
  const wsHost = window.location.hostname + ':8000'
  const wsUrl = `${wsProtocol}://${wsHost}/api/v1/ws/ssh/${selectedDeviceId.value}?token=${encodeURIComponent(token || '')}`
  console.log('[WebSSH] Connecting to:', wsUrl.substring(0, 80) + '...')
  ws = new WebSocket(wsUrl)

  ws.onopen = () => {
    console.log('[WebSSH] WebSocket onopen fired')
    connected.value = true
    if (terminal) {
      terminal.writeln('已连接到设备')
    }
  }

  ws.onmessage = (event) => {
    try {
      const msg = JSON.parse(event.data)
      if (msg.type === 'output' && terminal) {
        terminal.write(msg.data)
      } else if (msg.type === 'error' && terminal) {
        terminal.writeln(`\x1b[31m${msg.message}\x1b[0m`)
      } else if (msg.type === 'connected' && terminal) {
        terminal.writeln(msg.message)
      }
    } catch {}
  }

  ws.onclose = (event) => {
    console.log('[WebSSH] WebSocket onclose:', event.code, event.reason)
    connected.value = false
    if (terminal) {
      terminal.writeln('\n连接已断开')
    }
  }

  ws.onerror = (err) => {
    console.error('[WebSSH] WebSocket onerror:', err)
    connected.value = false
    if (terminal) {
      terminal.writeln('\x1b[31m连接错误\x1b[0m')
    }
  }
}

const disconnect = () => {
  if (ws) {
    ws.close()
    ws = null
  }
  if (terminal) {
    terminal.dispose()
    terminal = null
    fitAddon = null
  }
  connected.value = false
}

onMounted(loadDevices)
onBeforeUnmount(() => { disconnect() })
</script>
