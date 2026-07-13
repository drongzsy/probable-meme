<template>
  <div class="config-version">
    <el-card>
      <template #header>
        <div style="display: flex; justify-content: space-between; align-items: center">
          <span>配置版本管理</span>
          <el-select v-model="selectedDevice" placeholder="选择设备" clearable style="width: 200px" @change="loadVersions">
            <el-option v-for="device in devices" :key="device.id" :label="device.hostname" :value="device.id" />
          </el-select>
        </div>
      </template>

      <el-table :data="versions" v-loading="loading" stripe>
        <el-table-column prop="version_number" label="版本号" width="80" />
        <el-table-column prop="device_id" label="设备ID" width="80" />
        <el-table-column prop="change_description" label="变更描述" show-overflow-tooltip />
        <el-table-column prop="created_by" label="操作人" width="100" />
        <el-table-column prop="created_at" label="创建时间" width="180" />
        <el-table-column label="操作" width="200">
          <template #default="{ row }">
            <el-button type="primary" link @click="handleView(row)">查看</el-button>
            <el-button type="warning" link @click="handleCompare(row)">对比</el-button>
            <el-button type="danger" link @click="handleRollback(row)">回滚</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- 查看配置对话框 -->
    <el-dialog v-model="viewDialogVisible" title="配置详情" width="800px">
      <div style="margin-bottom: 16px">
        <el-descriptions :column="2" border>
          <el-descriptions-item label="版本号">{{ currentVersion?.version_number }}</el-descriptions-item>
          <el-descriptions-item label="设备ID">{{ currentVersion?.device_id }}</el-descriptions-item>
          <el-descriptions-item label="变更描述">{{ currentVersion?.change_description }}</el-descriptions-item>
          <el-descriptions-item label="创建时间">{{ currentVersion?.created_at }}</el-descriptions-item>
        </el-descriptions>
      </div>
      <h4>配置快照</h4>
      <pre style="background: #f5f5f5; padding: 12px; border-radius: 4px; max-height: 400px; overflow-y: auto">{{ currentVersion?.config_snapshot }}</pre>
    </el-dialog>

    <!-- 配置对比对话框 -->
    <el-dialog v-model="compareDialogVisible" title="配置对比" width="1200px">
      <div style="display: flex; gap: 16px; margin-bottom: 16px">
        <el-select v-model="compareVersion1" placeholder="选择版本1" style="flex: 1">
          <el-option v-for="v in versions" :key="v.id" :label="`V${v.version_number} - ${v.change_description}`" :value="v.id" />
        </el-select>
        <el-select v-model="compareVersion2" placeholder="选择版本2" style="flex: 1">
          <el-option v-for="v in versions" :key="v.id" :label="`V${v.version_number} - ${v.change_description}`" :value="v.id" />
        </el-select>
        <el-button type="primary" @click="handleCompareVersions">对比</el-button>
      </div>
      <div v-if="diffResult" style="display: flex; gap: 16px">
        <div style="flex: 1">
          <h4>版本 {{ diffResult.version1?.version_number }}</h4>
          <pre style="background: #f5f5f5; padding: 12px; border-radius: 4px; max-height: 400px; overflow-y: auto">{{ diffResult.version1?.config_snapshot }}</pre>
        </div>
        <div style="flex: 1">
          <h4>版本 {{ diffResult.version2?.version_number }}</h4>
          <pre style="background: #f5f5f5; padding: 12px; border-radius: 4px; max-height: 400px; overflow-y: auto">{{ diffResult.version2?.config_snapshot }}</pre>
        </div>
      </div>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus/es/components/message/index'
import { ElMessageBox } from 'element-plus/es/components/message-box/index'
import request from '../../api/request'

const loading = ref(false)
const selectedDevice = ref<number | null>(null)
const devices = ref<any[]>([])
const versions = ref<any[]>([])

// 查看配置
const viewDialogVisible = ref(false)
const currentVersion = ref<any>(null)

// 配置对比
const compareDialogVisible = ref(false)
const compareVersion1 = ref<number | null>(null)
const compareVersion2 = ref<number | null>(null)
const diffResult = ref<any>(null)

// 加载设备列表
const loadDevices = async () => {
  try {
    const res: any = await request.get('/devices')
    devices.value = res || []
  } catch {
    devices.value = []
  }
}

// 加载版本列表
const loadVersions = async () => {
  loading.value = true
  try {
    const params = selectedDevice.value ? { device_id: selectedDevice.value } : {}
    const res: any = await request.get('/config-versions', { params })
    versions.value = res || []
  } catch {
    versions.value = []
  } finally {
    loading.value = false
  }
}

// 查看配置
const handleView = (version: any) => {
  currentVersion.value = version
  viewDialogVisible.value = true
}

// 打开对比对话框
const handleCompare = (version: any) => {
  compareVersion1.value = version.id
  compareVersion2.value = null
  diffResult.value = null
  compareDialogVisible.value = true
}

// 对比两个版本
const handleCompareVersions = async () => {
  if (!compareVersion1.value || !compareVersion2.value) {
    ElMessage.warning('请选择两个版本')
    return
  }
  try {
    const res: any = await request.get('/config-versions/compare', {
      params: { version1: compareVersion1.value, version2: compareVersion2.value }
    })
    diffResult.value = res
  } catch {
    ElMessage.error('对比失败')
  }
}

// 回滚配置
const handleRollback = async (version: any) => {
  try {
    await ElMessageBox.confirm(
      `确定要回滚到版本 V${version.version_number} 吗？此操作将覆盖当前配置。`,
      '确认回滚',
      { type: 'warning' }
    )
    await request.post(`/config-versions/${version.id}/rollback`)
    ElMessage.success('回滚成功')
    loadVersions()
  } catch {
    // 取消回滚
  }
}

onMounted(() => {
  loadDevices()
  loadVersions()
})
</script>

<style scoped>
.config-version { padding: 16px; }
</style>
