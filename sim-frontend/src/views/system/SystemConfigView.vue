<template>
  <div class="system-config">
    <el-card shadow="never">
      <template #header>
        <div class="card-header">
          <span>系统配置</span>
          <el-button type="primary" @click="showAddDialog">新增配置</el-button>
        </div>
      </template>
      <el-table :data="configs" v-loading="loading" stripe>
        <el-table-column prop="config_key" label="配置键" width="200" />
        <el-table-column label="配置值" show-overflow-tooltip>
          <template #default="{ row }">
            <span v-if="row.is_secret && row.config_value">{{ row.config_value }}</span>
            <span v-else>{{ row.config_value }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="description" label="描述" show-overflow-tooltip />
        <el-table-column label="密钥" width="90">
          <template #default="{ row }">
            <el-tag v-if="row.is_secret" type="warning">Secret</el-tag>
            <span v-else>普通</span>
          </template>
        </el-table-column>
        <el-table-column prop="updated_by" label="更新者" width="100" />
        <el-table-column prop="updated_at" label="更新时间" width="180">
          <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="160">
          <template #default="{ row }">
            <el-button size="small" @click="editConfig(row)">编辑</el-button>
            <el-popconfirm title="确定删除?" @confirm="deleteConfig(row.config_key)">
              <template #reference>
                <el-button size="small" type="danger">删除</el-button>
              </template>
            </el-popconfirm>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog v-model="dialogVisible" :title="editingKey ? '编辑配置' : '新增配置'" width="500px">
      <el-form :model="form" label-width="80px">
        <el-form-item label="配置键">
          <el-input v-model="form.config_key" :disabled="!!editingKey" placeholder="例如: app.maintenance_mode" />
        </el-form-item>
        <el-form-item label="配置值">
          <el-input
            v-model="form.config_value"
            type="textarea"
            :rows="3"
            :placeholder="editingIsSecret ? '密钥已脱敏，留空表示保留当前值' : '配置值'"
          />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="form.description" placeholder="配置说明" />
        </el-form-item>
        <el-form-item v-if="editingIsSecret" label="提示">
          <span class="secret-tip">当前项被识别为密钥类配置，值不会在页面上明文显示。</span>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" @click="saveConfig">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus/es/components/message/index'
import { listSystemConfigs, createSystemConfig, updateSystemConfig, deleteSystemConfig as deleteConfigApi } from '@/api/system'

interface ConfigItem {
  id: number
  config_key: string
  config_value: string | null
  description: string | null
  updated_by: string | null
  updated_at: string
  is_secret?: boolean
}

const configs = ref<ConfigItem[]>([])
const loading = ref(false)
const dialogVisible = ref(false)
const editingKey = ref<string | null>(null)
const editingIsSecret = ref(false)
const form = ref({ config_key: '', config_value: '', description: '' })

const formatTime = (iso: string) => iso ? new Date(iso).toLocaleString('zh-CN') : ''

const loadConfigs = async () => {
  loading.value = true
  try {
    configs.value = await listSystemConfigs() as unknown as ConfigItem[]
  } catch {
    ElMessage.error('加载配置失败')
  } finally {
    loading.value = false
  }
}

const showAddDialog = () => {
  editingKey.value = null
  editingIsSecret.value = false
  form.value = { config_key: '', config_value: '', description: '' }
  dialogVisible.value = true
}

const editConfig = (row: ConfigItem) => {
  editingKey.value = row.config_key
  editingIsSecret.value = !!row.is_secret
  form.value = { config_key: row.config_key, config_value: row.is_secret ? '' : (row.config_value || ''), description: row.description || '' }
  dialogVisible.value = true
}

const saveConfig = async () => {
  try {
    if (editingKey.value) {
      await updateSystemConfig(editingKey.value, {
        config_value: editingIsSecret.value && !form.value.config_value.trim() ? undefined : form.value.config_value,
        description: form.value.description,
      })
    } else {
      await createSystemConfig(form.value)
    }
    ElMessage.success('保存成功')
    dialogVisible.value = false
    loadConfigs()
  } catch {
    ElMessage.error('保存失败')
  }
}

const deleteConfig = async (key: string) => {
  try {
    await deleteConfigApi(key)
    ElMessage.success('删除成功')
    loadConfigs()
  } catch {
    ElMessage.error('删除失败')
  }
}

onMounted(loadConfigs)
</script>

<style scoped>
.card-header { display: flex; justify-content: space-between; align-items: center; }
.secret-tip { color: #b45309; }
</style>
