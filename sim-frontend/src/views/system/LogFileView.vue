<template>
  <div class="log-file">
    <el-card shadow="never">
      <template #header>
        <div class="card-header">
          <span>日志文件</span>
          <el-button @click="loadFiles">刷新</el-button>
        </div>
      </template>
      <el-table :data="files" v-loading="loading" stripe>
        <el-table-column prop="filename" label="文件名" width="200" />
        <el-table-column label="大小" width="120">
          <template #default="{ row }">{{ formatSize(row.size_bytes) }}</template>
        </el-table-column>
        <el-table-column prop="lines" label="行数" width="80" />
        <el-table-column prop="last_modified" label="最后修改" width="180">
          <template #default="{ row }">{{ formatTime(row.last_modified) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="120">
          <template #default="{ row }">
            <el-button size="small" @click="viewLog(row.filename)">查看</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog v-model="logVisible" :title="`日志: ${currentFile}`" width="80%">
      <el-input v-model="logContent" type="textarea" :rows="25" readonly />
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus/es/components/message/index'
import { listLogFiles, readLogFile } from '@/api/system'

interface LogFile { filename: string; size_bytes: number; last_modified: string; lines: number }

const files = ref<LogFile[]>([])
const loading = ref(false)
const logVisible = ref(false)
const currentFile = ref('')
const logContent = ref('')

const formatSize = (bytes: number) => {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1048576) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1048576).toFixed(1)} MB`
}
const formatTime = (iso: string) => iso ? new Date(iso).toLocaleString('zh-CN') : ''

const loadFiles = async () => {
  loading.value = true
  try {
    files.value = await listLogFiles() as unknown as LogFile[]
  } catch {
    ElMessage.error('加载日志列表失败')
  } finally {
    loading.value = false
  }
}

const viewLog = async (filename: string) => {
  currentFile.value = filename
  try {
    const res = await readLogFile(filename, 500) as unknown as { content: string }
    logContent.value = res.content
    logVisible.value = true
  } catch {
    ElMessage.error('读取日志失败')
  }
}

onMounted(loadFiles)
</script>

<style scoped>
.card-header { display: flex; justify-content: space-between; align-items: center; }
</style>
