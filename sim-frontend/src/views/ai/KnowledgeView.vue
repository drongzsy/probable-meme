<template>
  <div class="knowledge-view">
    <el-card style="margin-bottom: 16px" shadow="never">
      <div style="display: flex; justify-content: space-between; align-items: center; gap: 16px; flex-wrap: wrap">
        <div>
          <div style="font-weight: 600; margin-bottom: 4px">知识库状态</div>
          <div style="color: #909399; font-size: 12px">
            <span>Provider: {{ knowledgeHealth?.provider || 'unknown' }}</span>
            <span style="margin-left: 12px">Workspace: {{ knowledgeHealth?.workspace_slug || '-' }}</span>
            <span style="margin-left: 12px">文档数: {{ knowledgeHealth?.document_count ?? '-' }}</span>
          </div>
        </div>
        <div style="display: flex; align-items: center; gap: 8px">
          <el-tag :type="knowledgeHealth?.available ? 'success' : 'warning'">
            {{ knowledgeHealth?.available ? '可用' : '降级' }}
          </el-tag>
          <el-button size="small" @click="loadHealth" :loading="healthLoading">刷新健康检查</el-button>
        </div>
      </div>
      <div v-if="knowledgeHealth?.upload_policy" style="margin-top: 10px; color: #606266; font-size: 12px">
        支持格式: {{ knowledgeHealth.upload_policy.allowed_extensions?.join(', ') }}，单文件最大 {{ knowledgeHealth.upload_policy.max_file_size_mb }}MB，单次最多 {{ knowledgeHealth.upload_policy.max_upload_files }} 个文件
      </div>
    </el-card>
    <el-tabs v-model="activeTab">
      <!-- 知识库问答 -->
      <el-tab-pane label="知识库问答" name="ask">
        <div class="chat-container">
          <div class="messages" ref="messagesEl">
            <div v-for="(msg, i) in messages" :key="i" :class="['message', msg.role]">
              <div class="content">{{ msg.content }}</div>
            </div>
          </div>
          <div class="input-area">
            <el-input v-model="askInput" placeholder="输入问题..." @keyup.enter="handleAsk" :disabled="loading" />
            <el-button type="primary" @click="handleAsk" :loading="loading" style="margin-left: 8px">发送</el-button>
          </div>
        </div>
      </el-tab-pane>

      <!-- 文档管理 -->
      <el-tab-pane label="文档管理" name="docs">
        <div style="padding: 20px">
          <el-upload
            :action="uploadUrl"
            :headers="uploadHeaders"
            :on-success="handleUploadSuccess"
            :on-error="handleUploadError"
            :file-list="fileList"
            drag
          >
            <el-icon style="font-size: 40px; color: #909399"><upload-filled /></el-icon>
            <div>将文件拖到此处，或<em>点击上传</em></div>
            <template #tip>
              <div style="color: #909399; font-size: 12px">支持 PDF、TXT、MD 格式文件</div>
            </template>
          </el-upload>

          <el-table :data="documents" style="margin-top: 20px" v-loading="docsLoading">
            <el-table-column prop="filename" label="文件名" />
            <el-table-column prop="size" label="大小" width="100">
              <template #default="{ row }">{{ formatSize(row.size) }}</template>
            </el-table-column>
            <el-table-column prop="status" label="状态" width="100">
              <template #default="{ row }">
                <el-tag :type="row.status === 'ready' ? 'success' : 'warning'">{{ row.status === 'ready' ? '已就绪' : '处理中' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="created_at" label="上传时间" width="180" />
            <el-table-column label="操作" width="100">
              <template #default="{ row }">
                <el-button type="danger" link @click="handleDelete(row)">删除</el-button>
              </template>
            </el-table-column>
          </el-table>
        </div>
      </el-tab-pane>

      <!-- 检索测试 -->
      <el-tab-pane label="检索测试" name="search">
        <div style="max-width: 800px; margin: 0 auto; padding: 20px">
          <el-input v-model="searchQuery" type="textarea" :rows="3" placeholder="输入检索关键词..." />
          <el-button type="primary" @click="handleSearch" :loading="searchLoading" style="margin-top: 8px">检索</el-button>
          <div v-if="searchResults.length" style="margin-top: 20px">
            <h4>检索结果</h4>
            <el-card v-for="(result, i) in searchResults" :key="i" style="margin-bottom: 12px">
              <div style="font-weight: bold; margin-bottom: 8px">相关度: {{ (result.score * 100).toFixed(1) }}%</div>
              <div style="white-space: pre-wrap; color: #606266">{{ result.content }}</div>
            </el-card>
          </div>
        </div>
      </el-tab-pane>
    </el-tabs>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, nextTick } from 'vue'
import { UploadFilled } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus/es/components/message/index'
import { ElMessageBox } from 'element-plus/es/components/message-box/index'
import { askKnowledge } from '../../api/ai'
import request from '../../api/request'

const activeTab = ref('ask')
const loading = ref(false)
const docsLoading = ref(false)
const searchLoading = ref(false)
const healthLoading = ref(false)
const knowledgeHealth = ref<any>(null)

// 上传配置
const uploadUrl = '/api/v1/ai/knowledge/upload'
const uploadHeaders = computed(() => ({
  Authorization: `Bearer ${localStorage.getItem('token')}`
}))
const fileList = ref([])
const documents = ref<any[]>([])

// 知识库问答
const messages = ref<{ role: string; content: string }[]>([])
const askInput = ref('')
const messagesEl = ref<HTMLElement>()

const handleAsk = async () => {
  if (!askInput.value.trim()) return
  const question = askInput.value
  messages.value.push({ role: 'user', content: question })
  askInput.value = ''
  loading.value = true
  try {
    const data: any = await askKnowledge({ question })
    messages.value.push({ role: 'assistant', content: data.answer || '暂无回答' })
  } catch {
    messages.value.push({ role: 'assistant', content: '请求失败，请稍后重试' })
  } finally {
    loading.value = false
    await nextTick()
    if (messagesEl.value) messagesEl.value.scrollTop = messagesEl.value.scrollHeight
  }
}

// 文档管理
const handleUploadSuccess = (response: any) => {
  ElMessage.success('上传成功')
  loadDocuments()
}

const handleUploadError = () => {
  ElMessage.error('上传失败')
}

const loadDocuments = async () => {
  docsLoading.value = true
  try {
    const res: any = await request.get('/ai/knowledge/documents')
    documents.value = res || []
  } catch {
    documents.value = []
  } finally {
    docsLoading.value = false
  }
}

const loadHealth = async () => {
  healthLoading.value = true
  try {
    knowledgeHealth.value = await request.get('/ai/knowledge/health')
  } catch {
    knowledgeHealth.value = { available: false, provider: 'anythingllm' }
  } finally {
    healthLoading.value = false
  }
}

const handleDelete = async (doc: any) => {
  try {
    await ElMessageBox.confirm('确定删除该文档？', '提示', { type: 'warning' })
    await request.delete(`/ai/knowledge/documents/${doc.id}`)
    ElMessage.success('删除成功')
    loadDocuments()
  } catch {
    // 取消删除
  }
}

const formatSize = (bytes: number) => {
  if (bytes < 1024) return bytes + ' B'
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB'
  return (bytes / (1024 * 1024)).toFixed(1) + ' MB'
}

// 检索测试
const searchQuery = ref('')
const searchResults = ref<any[]>([])

const handleSearch = async () => {
  if (!searchQuery.value.trim()) return
  searchLoading.value = true
  try {
    const res: any = await request.post('/ai/knowledge/search', { query: searchQuery.value })
    searchResults.value = res || []
  } catch {
    searchResults.value = []
    ElMessage.error('检索失败')
  } finally {
    searchLoading.value = false
  }
}

onMounted(() => {
  loadDocuments()
  loadHealth()
})
</script>

<style scoped>
.knowledge-view { padding: 16px; height: calc(100vh - 120px); }
.chat-container { display: flex; flex-direction: column; height: calc(100vh - 200px); }
.messages { flex: 1; overflow-y: auto; padding: 16px; }
.message { margin-bottom: 12px; }
.message.user .content { background: #409eff; color: white; margin-left: 40px; }
.message.assistant .content { background: #f5f5f5; margin-right: 40px; }
.message .content { padding: 12px; border-radius: 8px; white-space: pre-wrap; }
.input-area { display: flex; padding: 16px 0; }
</style>
