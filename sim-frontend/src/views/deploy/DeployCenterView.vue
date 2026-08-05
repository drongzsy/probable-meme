<template>
  <div class="deploy-center">
    <el-tabs v-model="activeTab">
      <!-- 配置下发 -->
      <el-tab-pane label="新建任务" name="deploy">
        <el-form :model="deployForm" label-width="100px" style="max-width: 800px">
          <el-form-item label="任务名称">
            <el-input v-model="deployForm.name" placeholder="输入本次配置任务名称" />
          </el-form-item>
          <el-form-item label="目标设备">
            <el-select v-model="deployForm.device_ids" multiple placeholder="选择设备" style="width: 100%">
              <el-option v-for="device in devices" :key="device.id" :label="device.hostname" :value="device.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="下发引擎">
            <el-radio-group v-model="deployForm.engine">
              <el-radio label="netmiko">Netmiko</el-radio>
              <el-radio label="ansible">Ansible</el-radio>
            </el-radio-group>
          </el-form-item>
          <el-form-item label="配置内容">
            <el-input v-model="deployForm.config_content" type="textarea" :rows="15" placeholder="输入VRP配置命令..." />
          </el-form-item>
          <el-form-item>
            <el-button type="primary" @click="handleDeploy" :loading="deploying">创建任务</el-button>
            <el-button @click="handleValidate">校验配置</el-button>
          </el-form-item>
        </el-form>
      </el-tab-pane>

      <!-- 下发任务列表 -->
      <el-tab-pane label="任务管理" name="tasks">
        <el-table :data="tasks" v-loading="tasksLoading" stripe>
          <el-table-column prop="name" label="任务名称" />
          <el-table-column prop="source" label="来源" width="100" />
          <el-table-column prop="planned_at" label="计划日期" width="180" />
          <el-table-column prop="created_at" label="创建时间" width="180" />
          <el-table-column label="操作" width="100">
            <template #default="{ row }">
              <el-button type="primary" link @click="handleViewDetail(row)">详情</el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-tab-pane>

      <!-- 配置模板 -->
      <el-tab-pane label="配置模板" name="templates">
        <div style="margin-bottom: 16px">
          <el-button type="primary" @click="showTemplateDialog = true">新建模板</el-button>
        </div>
        <el-table :data="templates" v-loading="templatesLoading" stripe>
          <el-table-column prop="name" label="模板名称" />
          <el-table-column prop="category" label="分类" width="100" />
          <el-table-column prop="description" label="描述" show-overflow-tooltip />
          <el-table-column prop="created_at" label="创建时间" width="180" />
          <el-table-column label="操作" width="120">
            <template #default="{ row }">
              <el-button type="primary" link @click="handleUseTemplate(row)">使用</el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-tab-pane>

      <el-tab-pane label="AI配置助手" name="ai">
        <el-form label-width="100px" style="max-width: 800px">
          <el-form-item label="需求描述"><el-input v-model="aiRequirement" type="textarea" :rows="5" placeholder="描述需要完成的多设备配置目标" /></el-form-item>
          <el-form-item label="目标设备"><el-select v-model="aiDeviceIds" multiple style="width: 100%"><el-option v-for="device in devices" :key="device.id" :label="device.hostname" :value="device.id" /></el-select></el-form-item>
          <el-form-item><el-button type="primary" :loading="aiLoading" @click="handleGenerateAiPlan">生成配置方案</el-button></el-form-item>
        </el-form>
        <div v-if="aiPlan">
          <p v-for="warning in aiPlan.warnings" :key="warning" style="color: #d97706">{{ warning }}</p>
          <el-card v-for="item in aiPlan.items" :key="item.device_id" style="margin: 8px 0">
            <template #header>{{ devices.find(device => device.id === item.device_id)?.hostname || item.device_id }}</template>
            <el-input v-model="item.config_content" type="textarea" :rows="8" />
          </el-card>
          <el-button type="success" @click="handleCreateAiBatch">创建待确认下发任务</el-button>
        </div>
      </el-tab-pane>
    </el-tabs>

    <!-- 任务详情对话框 -->
    <el-dialog v-model="detailDialogVisible" title="任务详情" width="800px">
      <el-descriptions :column="2" border><el-descriptions-item label="任务名称">{{ currentTask?.name }}</el-descriptions-item><el-descriptions-item label="来源">{{ currentTask?.source }}</el-descriptions-item></el-descriptions>
      <div v-for="item in currentTask?.items || []" :key="item.id" style="margin-top: 16px">
        <h4>设备 {{ item.device_id }} · {{ item.stage }}</h4>
        <pre style="background: #f5f5f5; padding: 12px; border-radius: 4px; max-height: 200px; overflow-y: auto">{{ item.config_content }}</pre>
        <el-button v-if="item.status === 'awaiting_confirmation'" type="warning" link @click="handleTaskConfirmation(item)">确认</el-button>
        <el-button v-if="item.status === 'confirmed'" type="success" link @click="handleSimulatedExecution(item)">执行模拟</el-button>
        <el-button v-if="item.status === 'deploying'" type="primary" link @click="handleVerification(item)">验证报告</el-button>
      </div>
    </el-dialog>

    <!-- 新建模板对话框 -->
    <el-dialog v-model="showTemplateDialog" title="新建配置模板" width="600px">
      <el-form :model="templateForm" label-width="80px">
        <el-form-item label="模板名称">
          <el-input v-model="templateForm.name" placeholder="输入模板名称" />
        </el-form-item>
        <el-form-item label="分类">
          <el-input v-model="templateForm.category" placeholder="输入分类" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="templateForm.description" type="textarea" :rows="2" />
        </el-form-item>
        <el-form-item label="配置内容">
          <el-input v-model="templateForm.content" type="textarea" :rows="10" placeholder="输入配置模板..." />
        </el-form-item>
        <el-form-item label="变量">
          <el-input v-model="templateForm.variables" type="textarea" :rows="3" placeholder='JSON格式，如 {"hostname": {"required": true}}' />
        </el-form-item>
        <el-form-item label="预览变量值">
          <el-input v-model="previewVariables" type="textarea" :rows="3" placeholder='JSON格式，如 {"hostname": "Router01"}' />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showTemplateDialog = false">取消</el-button>
        <el-button @click="handleTemplatePreview">渲染预览</el-button>
        <el-button type="primary" @click="handleCreateTemplate">确定</el-button>
      </template>
    </el-dialog>
    <el-dialog v-model="previewVisible" title="渲染预览" width="600px">
      <pre>{{ previewContent }}</pre>
    </el-dialog>
    <el-dialog v-model="verificationVisible" title="验证报告" width="560px">
      <el-descriptions :column="1" border>
        <el-descriptions-item label="任务ID">{{ verificationReport?.task_id }}</el-descriptions-item>
        <el-descriptions-item label="设备ID">{{ verificationReport?.device_id }}</el-descriptions-item>
        <el-descriptions-item label="执行模式">{{ verificationReport?.mode }}</el-descriptions-item>
        <el-descriptions-item label="验证结果">{{ verificationReport?.verification }}</el-descriptions-item>
        <el-descriptions-item label="处理结果">{{ verificationReport?.result || verificationReport?.rollback }}</el-descriptions-item>
      </el-descriptions>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus/es/components/message/index'
import request from '../../api/request'
import { confirmDeployTask, createDeployBatch, executeDeployTask, getDeployBatch, getDeployBatches, renderTemplate, verifyDeployTask } from '../../api/deploy'
import { generateConfigPlan } from '../../api/ai'

const activeTab = ref('deploy')
const deploying = ref(false)
const tasksLoading = ref(false)
const templatesLoading = ref(false)
const detailDialogVisible = ref(false)
const showTemplateDialog = ref(false)
const previewVisible = ref(false)
const previewContent = ref('')
const previewVariables = ref('')
const verificationVisible = ref(false)
const verificationReport = ref<any>(null)
const aiRequirement = ref('')
const aiDeviceIds = ref<number[]>([])
const aiLoading = ref(false)
const aiPlan = ref<any>(null)

// 设备列表
const devices = ref<any[]>([])

// 下发表单
const deployForm = ref({
  name: '',
  device_ids: [] as number[],
  engine: 'netmiko',
  config_content: ''
})

// 任务列表
const tasks = ref<any[]>([])
const currentTask = ref<any>(null)

// 模板列表
const templates = ref<any[]>([])
const templateForm = ref({
  name: '',
  category: '',
  description: '',
  content: '',
  variables: ''
})

// 加载设备列表
const loadDevices = async () => {
  try {
    const res: any = await request.get('/devices')
    devices.value = res || []
  } catch {
    devices.value = []
  }
}

// 加载任务列表
const loadTasks = async () => {
  tasksLoading.value = true
  try {
    const res: any = await getDeployBatches()
    tasks.value = res || []
  } catch {
    tasks.value = []
  } finally {
    tasksLoading.value = false
  }
}

// 加载模板列表
const loadTemplates = async () => {
  templatesLoading.value = true
  try {
    const res: any = await request.get('/config-templates')
    templates.value = res || []
  } catch {
    templates.value = []
  } finally {
    templatesLoading.value = false
  }
}

// 下发配置
const handleDeploy = async () => {
  if (!deployForm.value.device_ids.length) {
    ElMessage.warning('请选择目标设备')
    return
  }
  if (!deployForm.value.config_content.trim()) {
    ElMessage.warning('请输入配置内容')
    return
  }
  deploying.value = true
  try {
    await createDeployBatch({
      name: deployForm.value.name.trim() || `配置任务 ${new Date().toLocaleString()}`,
      source: 'manual', engine: deployForm.value.engine,
      items: deployForm.value.device_ids.map(device_id => ({ device_id, config_content: deployForm.value.config_content })),
    })
    ElMessage.success('配置任务已创建，请在任务管理中确认后执行')
    loadTasks()
    activeTab.value = 'tasks'
  } catch (error: any) {
    ElMessage.error(error.response?.data?.detail || '下发失败')
  } finally {
    deploying.value = false
  }
}

const handleGenerateAiPlan = async () => {
  if (!aiRequirement.value.trim() || !aiDeviceIds.value.length) return ElMessage.warning('请输入需求并选择设备')
  aiLoading.value = true
  try {
    aiPlan.value = await generateConfigPlan({ natural_language: aiRequirement.value, devices: devices.value.filter(device => aiDeviceIds.value.includes(device.id)).map(device => ({ device_id: device.id, hostname: device.hostname, role: device.network_role || 'unknown' })) })
  } catch (error: any) { ElMessage.error(error.response?.data?.detail || '配置方案生成失败') } finally { aiLoading.value = false }
}

const handleCreateAiBatch = async () => {
  if (!aiPlan.value?.items?.length) return
  try {
    await createDeployBatch({ name: `AI配置任务 ${new Date().toLocaleString()}`, source: 'ai', items: aiPlan.value.items })
    ElMessage.success('AI方案已创建为待确认任务')
    activeTab.value = 'tasks'; loadTasks()
  } catch (error: any) { ElMessage.error(error.response?.data?.detail || '创建任务失败') }
}

// 校验配置
const handleValidate = async () => {
  if (!deployForm.value.config_content.trim()) {
    ElMessage.warning('请输入配置内容')
    return
  }
  try {
    const res: any = await request.post('/deploy/validate', {
      config_content: deployForm.value.config_content
    })
    if (res?.valid) {
      ElMessage.success('配置校验通过')
    } else {
      ElMessage.warning(`配置校验失败: ${res?.errors?.join(', ')}`)
    }
  } catch (error: any) {
    ElMessage.error('校验失败')
  }
}

// 查看任务详情
const handleViewDetail = async (task: any) => {
  try {
    const res: any = await getDeployBatch(task.id)
    currentTask.value = res
    detailDialogVisible.value = true
  } catch {
    ElMessage.error('获取详情失败')
  }
}

// 使用模板
const handleUseTemplate = (template: any) => {
  deployForm.value.config_content = template.content
  activeTab.value = 'deploy'
}

// 创建模板
const handleCreateTemplate = async () => {
  try {
    let variables = {}
    if (templateForm.value.variables) {
      try {
        variables = JSON.parse(templateForm.value.variables)
      } catch {
        ElMessage.error('变量格式必须为有效的JSON')
        return
      }
    }
    await request.post('/config-templates', {
      ...templateForm.value,
      variables
    })
    ElMessage.success('模板创建成功')
    showTemplateDialog.value = false
    loadTemplates()
  } catch (error: any) {
    ElMessage.error(error.response?.data?.detail || '创建失败')
  }
}

const handleTemplatePreview = async () => {
  try {
    const variables = previewVariables.value ? JSON.parse(previewVariables.value) : {}
    const payload: any = { content: templateForm.value.content, variables }
    if (templateForm.value.variables) {
      payload.declarations = JSON.parse(templateForm.value.variables)
    }
    const res: any = await renderTemplate(payload)
    previewContent.value = res.rendered
    previewVisible.value = true
  } catch (error: any) {
    ElMessage.error(error.response?.data?.detail || '渲染预览失败')
  }
}

const handleTaskConfirmation = async (task: any, riskConfirm = false) => {
  try {
    await confirmDeployTask(task.id, riskConfirm)
    ElMessage.success(riskConfirm ? '高风险二次确认完成' : '任务已确认')
    loadTasks()
  } catch (error: any) {
    ElMessage.error(error.response?.data?.detail || '确认失败')
  }
}

const handleSimulatedExecution = async (task: any) => {
  try {
    await executeDeployTask(task.id)
    ElMessage.success('模拟执行完成')
    loadTasks()
  } catch (error: any) {
    ElMessage.error(error.response?.data?.detail || '模拟执行失败')
  }
}

const handleVerification = async (task: any) => {
  try {
    verificationReport.value = await verifyDeployTask(task.id)
    verificationVisible.value = true
    await loadTasks()
  } catch (error: any) {
    ElMessage.error(error.response?.data?.detail || '验证失败')
  }
}

// 状态类型
const getStatusType = (status: string) => {
  const map: Record<string, string> = {
    'success': 'success',
    'failed': 'danger',
    'deploying': 'warning',
    'rolled_back': 'info'
  }
  return map[status] || 'info'
}

onMounted(() => {
  loadDevices()
  loadTasks()
  loadTemplates()
})
</script>

<style scoped>
.deploy-center { padding: 16px; }
</style>
