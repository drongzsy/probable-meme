<template>
  <div>
    <div style="display: flex; justify-content: space-between; margin-bottom: 16px">
      <el-input v-model="search" placeholder="搜索设备..." style="width: 300px" clearable />
      <el-button type="primary" @click="showAdd = true">添加设备</el-button>
    </div>

    <el-table :data="filteredDevices" stripe border>
      <el-table-column prop="hostname" label="主机名" width="150" />
      <el-table-column prop="mgmt_ip" label="管理IP" width="150" />
      <el-table-column prop="device_type" label="类型" width="100" />
      <el-table-column prop="vendor" label="厂商" width="100" />
      <el-table-column prop="model" label="型号" width="120" />
      <el-table-column label="状态" width="100">
        <template #default="{ row }">
          <el-tag :type="statusType(row.status)">{{ row.status }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="200">
        <template #default="{ row }">
          <el-button size="small" @click="openWebSSH(row)">终端</el-button>
          <el-button size="small" type="danger" @click="handleDelete(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <!-- 添加设备弹窗 -->
    <el-dialog v-model="showAdd" title="添加设备" width="500px">
      <el-form :model="addForm" label-width="80px">
        <el-form-item label="主机名"><el-input v-model="addForm.hostname" /></el-form-item>
        <el-form-item label="管理IP"><el-input v-model="addForm.mgmt_ip" /></el-form-item>
        <el-form-item label="SSH端口"><el-input-number v-model="addForm.ssh_port" :min="1" :max="65535" /></el-form-item>
        <el-form-item label="设备类型">
          <el-select v-model="addForm.device_type">
            <el-option label="路由器" value="router" />
            <el-option label="二层交换机" value="switch_l2" />
            <el-option label="三层交换机" value="switch_l3" />
            <el-option label="防火墙" value="firewall" />
          </el-select>
        </el-form-item>
        <el-form-item label="型号"><el-input v-model="addForm.model" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showAdd = false">取消</el-button>
        <el-button type="primary" @click="handleAdd">确定</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus/es/components/message/index'
import { ElMessageBox } from 'element-plus/es/components/message-box/index'
import { getDevices, createDevice, deleteDevice } from '../../api/device'

const router = useRouter()
const devices = ref<any[]>([])
const search = ref('')
const showAdd = ref(false)
const addForm = ref({ hostname: '', mgmt_ip: '', ssh_port: 22, device_type: 'router', model: '', topology_id: 1 })

const filteredDevices = computed(() => {
  if (!search.value) return devices.value
  const s = search.value.toLowerCase()
  return devices.value.filter(d => d.hostname.toLowerCase().includes(s) || d.mgmt_ip.includes(s))
})

const statusType = (status: string) => {
  return { online: 'success', offline: 'danger', maintenance: 'warning', unknown: 'info' }[status] || 'info'
}

const loadDevices = async () => {
  try { devices.value = await getDevices() as any } catch {}
}

const handleAdd = async () => {
  try {
    await createDevice(addForm.value)
    ElMessage.success('设备添加成功')
    showAdd.value = false
    loadDevices()
  } catch {}
}

const handleDelete = async (device: any) => {
  await ElMessageBox.confirm(`确定删除设备 ${device.hostname}？`, '确认')
  try {
    await deleteDevice(device.id)
    ElMessage.success('设备已删除')
    loadDevices()
  } catch {}
}

const openWebSSH = (device: any) => {
  router.push(`/webssh/${device.id}`)
}

onMounted(loadDevices)
</script>
