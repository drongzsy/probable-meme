<template>
  <div class="ai-assistant">
    <!-- 导航按钮 -->
    <div style="display: flex; gap: 8px; margin-bottom: 16px">
      <el-button :type="activeTab === 'ask' ? 'primary' : 'default'" @click="activeTab = 'ask'">知识库问答</el-button>
      <el-button :type="activeTab === 'review' ? 'primary' : 'default'" @click="activeTab = 'review'">配置审查</el-button>
      <el-button :type="activeTab === 'cli' ? 'primary' : 'default'" @click="activeTab = 'cli'">自然语言转CLI</el-button>
    </div>

    <!-- 知识库问答 -->
    <div v-show="activeTab === 'ask'">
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
    </div>

    <!-- 配置审查 -->
    <div v-show="activeTab === 'review'" style="padding: 20px">
      <h4>输入配置</h4>
      <el-input v-model="reviewInput" type="textarea" :rows="15" placeholder="粘贴华为VRP设备配置..." />
      <el-button type="primary" @click="handleReview" :loading="reviewLoading" style="margin-top: 12px">审查配置</el-button>
      <div v-if="reviewResult" style="margin-top: 20px">
        <h4>审查结果</h4>
        <p><strong>总体评估：</strong>{{ reviewResult.summary }}</p>
        <el-table :data="reviewResult.issues" stripe style="margin-top: 12px">
          <el-table-column prop="severity" label="级别" width="100">
            <template #default="{ row }">
              <el-tag :type="row.severity === 'high' ? 'danger' : row.severity === 'medium' ? 'warning' : 'info'">{{ row.severity }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="description" label="问题描述" />
          <el-table-column prop="suggestion" label="建议" />
        </el-table>
      </div>
    </div>

    <!-- 自然语言转CLI -->
    <div v-show="activeTab === 'cli'" style="max-width: 800px; margin: 0 auto; padding: 20px">
      <el-input v-model="cliInput" type="textarea" :rows="3" placeholder="用自然语言描述你想做的配置操作..." />
      <el-button type="primary" @click="handleCLI" :loading="cliLoading" style="margin-top: 8px">生成CLI命令</el-button>
      <div v-if="cliResult" style="margin-top: 20px">
        <h4>生成的CLI命令</h4>
        <pre style="background: #f5f5f5; padding: 16px; border-radius: 8px">{{ cliResult.commands.join('\n') }}</pre>
        <p><strong>解释：</strong>{{ cliResult.explanation }}</p>
        <el-alert v-if="cliResult.warnings.length" type="warning" :title="cliResult.warnings.join('; ')" style="margin-top: 8px" />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, nextTick } from 'vue'
import { askKnowledge, reviewConfig, generateCLI } from '../../api/ai'

const activeTab = ref('ask')
const loading = ref(false)
const reviewLoading = ref(false)
const cliLoading = ref(false)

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

// 配置审查
const reviewInput = ref('')
const reviewResult = ref<any>(null)

const handleReview = async () => {
  if (!reviewInput.value.trim()) return
  reviewLoading.value = true
  try {
    reviewResult.value = await reviewConfig({ config_text: reviewInput.value })
  } catch {
    reviewResult.value = { issues: [], summary: '审查失败，请稍后重试' }
  } finally {
    reviewLoading.value = false
  }
}

// 自然语言转CLI
const cliInput = ref('')
const cliResult = ref<any>(null)

const handleCLI = async () => {
  if (!cliInput.value.trim()) return
  cliLoading.value = true
  try {
    cliResult.value = await generateCLI({ natural_language: cliInput.value })
  } catch (e: any) {
    console.error('CLI生成失败:', e)
    const msg = e?.response?.data?.detail || e?.message || '生成失败，请稍后重试'
    cliResult.value = { commands: [], explanation: msg, warnings: [] }
  } finally {
    cliLoading.value = false
  }
}
</script>

<style scoped>
.ai-assistant { padding: 16px; }
.chat-container { display: flex; flex-direction: column; height: calc(100vh - 250px); }
.messages { flex: 1; overflow-y: auto; padding: 16px; }
.message { margin-bottom: 12px; }
.message.user .content { background: #409eff; color: white; margin-left: 40px; }
.message.assistant .content { background: #f5f5f5; margin-right: 40px; }
.message .content { padding: 12px; border-radius: 8px; white-space: pre-wrap; }
.input-area { display: flex; padding: 16px 0; }
</style>
