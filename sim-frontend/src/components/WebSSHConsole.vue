<template>
  <div ref="terminalEl" class="webssh-console"></div>
</template>

<script setup lang="ts">
import { nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { Terminal } from 'xterm'
import { FitAddon } from 'xterm-addon-fit'
import 'xterm/css/xterm.css'

const props = defineProps<{ deviceId: number; autoConnect?: boolean }>()
const emit = defineEmits<{
  status: [connected: boolean]
  output: [value: string]
  ready: [ready: boolean]
}>()

const terminalEl = ref<HTMLElement>()
let ws: WebSocket | null = null
let terminal: Terminal | null = null
let fitAddon: FitAddon | null = null
let resizeObserver: ResizeObserver | null = null
let connected = false
let sshReady = false

const setStatus = (value: boolean) => {
  connected = value
  emit('status', value)
}

const setReady = (value: boolean) => {
  sshReady = value
  emit('ready', value)
}

const initTerminal = async () => {
  await nextTick()
  if (!terminalEl.value || terminal) return

  terminal = new Terminal({
    theme: { background: '#0d151e', foreground: '#dce8f2', cursor: '#35c7d7', cursorAccent: '#0d151e' },
    fontFamily: 'monospace', fontSize: 13, cursorBlink: true, scrollback: 10000, convertEol: true,
  })
  fitAddon = new FitAddon()
  terminal.loadAddon(fitAddon)
  terminal.open(terminalEl.value)
  fitAddon.fit()

  resizeObserver = new ResizeObserver(() => {
    if (!fitAddon || !terminal) return
    fitAddon.fit()
    if (ws && connected) ws.send(JSON.stringify({ type: 'resize', cols: terminal.cols, rows: terminal.rows }))
  })
  resizeObserver.observe(terminalEl.value)

  terminal.onData((data: string) => {
    if (ws && connected && sshReady) ws.send(JSON.stringify({ type: 'input', data }))
  })
}

const disconnect = () => {
  if (ws) ws.close(1000)
  ws = null
  resizeObserver?.disconnect()
  resizeObserver = null
  terminal?.dispose()
  terminal = null
  fitAddon = null
  setReady(false)
  setStatus(false)
}

const connect = async () => {
  if (connected || ws) return
  await initTerminal()
  const token = localStorage.getItem('token') || ''
  const protocol = window.location.protocol === 'https:' ? 'wss' : 'ws'
  const host = `${window.location.hostname}:8000`
  const connection = new WebSocket(`${protocol}://${host}/api/v1/ws/ssh/${props.deviceId}?token=${encodeURIComponent(token)}`)
  ws = connection

  connection.onopen = () => {
    if (ws !== connection) return
    setStatus(true)
    setReady(false)
    terminal?.writeln('正在连接设备，请稍候...')
  }
  connection.onmessage = (event) => {
    if (ws !== connection) return
    try {
      const message = JSON.parse(event.data)
      if (message.type === 'output') {
        terminal?.write(message.data)
        emit('output', message.data)
      } else if (message.type === 'connected') {
        setReady(true)
        terminal?.writeln(message.message)
        terminal?.writeln('\x1b[32mSSH 已就绪，可以输入命令\x1b[0m')
      } else if (message.type === 'error') {
        setReady(false)
        terminal?.writeln(`\x1b[31m${message.message}\x1b[0m`)
      }
    } catch {
      terminal?.write(event.data)
      emit('output', event.data)
    }
  }
  connection.onclose = (event) => {
    if (ws !== connection) return
    ws = null
    setReady(false)
    setStatus(false)
    if (event.code !== 1000) terminal?.writeln('\x1b[33m连接已断开\x1b[0m')
  }
  connection.onerror = () => {
    if (ws !== connection) return
    setReady(false)
    setStatus(false)
    terminal?.writeln('\x1b[31m连接错误\x1b[0m')
  }
}

const send = (content: string) => {
  if (!ws || !connected || !sshReady || !content) return false
  ws.send(JSON.stringify({ type: 'input', data: content }))
  return true
}

watch(() => [props.deviceId, props.autoConnect] as const, ([deviceId, shouldConnect], previous) => {
  const previousAuto = previous?.[1]
  if (previous && previous[0] !== deviceId) disconnect()
  if (shouldConnect) connect()
  else if (previousAuto) disconnect()
}, { immediate: true })

onBeforeUnmount(disconnect)
defineExpose({ connect, disconnect, send })
</script>

<style scoped>
.webssh-console { width: 100%; height: 100%; min-height: 0; border-radius: 8px; overflow: hidden; }
</style>
