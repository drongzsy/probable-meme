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
    <WebSSHConsole
      v-if="selectedDeviceId"
      :device-id="selectedDeviceId"
      :auto-connect="connectRequested"
      style="width: 100%; height: calc(100vh - 220px)"
      @status="connected = $event"
    />
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { getDevices } from '../../api/device'
import WebSSHConsole from '../../components/WebSSHConsole.vue'

const route = useRoute()
const devices = ref<any[]>([])
const selectedDeviceId = ref<number | null>(null)
const connected = ref(false)
const connectRequested = ref(false)

const loadDevices = async () => {
  try {
    devices.value = await getDevices() as any
    const deviceId = route.params.deviceId
    if (deviceId) {
      selectedDeviceId.value = Number(deviceId)
      connectRequested.value = true
    }
  } catch {}
}

const connect = () => {
  if (!selectedDeviceId.value || connected.value) return
  connectRequested.value = true
}

const disconnect = () => {
  connectRequested.value = false
}

onMounted(loadDevices)
</script>
