import request from './request'

// 配置下发
export const createDeploy = (data: {
  device_ids: number[]
  config_content: string
  template_id?: number
  change_level?: string
  engine?: string
}) => request.post('/deploy', data)

export type DeployBatchItem = {
  device_id: number
  config_content: string
  template_id?: number
}

export const createDeployBatch = (data: {
  name: string
  description?: string
  source?: 'manual' | 'template' | 'ai'
  planned_at?: string
  engine?: string
  items: DeployBatchItem[]
}) => request.post('/deploy/batches', data)

export const getDeployBatches = () => request.get('/deploy/batches')

export const getDeployBatch = (batchId: number) => request.get(`/deploy/batches/${batchId}`)

export const getDeployTasks = (params?: { status?: string }) =>
  request.get('/deploy/tasks', { params })

export const getDeployTask = (taskId: number) =>
  request.get<any, any>(`/deploy/tasks/${taskId}`)

export const validateConfig = (data: { config_content: string }) =>
  request.post('/deploy/validate', data)

// 配置模板
export const getTemplates = () =>
  request.get('/config-templates')

export const createTemplate = (data: {
  name: string
  description?: string
  content: string
  variables?: Record<string, any>
  category?: string
}) => request.post('/config-templates', data)

export const renderTemplate = (data: { content: string; variables?: Record<string, any>; declarations?: Record<string, any> }) =>
  request.post('/config-templates/render', data)

export const confirmDeployTask = (taskId: number, riskConfirm = false) =>
  request.post(`/deploy/tasks/${taskId}/confirm`, { risk_confirm: riskConfirm })

export const executeDeployTask = (taskId: number) =>
  request.post(`/deploy/tasks/${taskId}/execute`)

export const verifyDeployTask = (taskId: number) =>
  request.post(`/deploy/tasks/${taskId}/verify`)

// 配置管理
export const getConfigVersions = (params?: { device_id?: number }) =>
  request.get('/config-versions', { params })

export const captureConfigVersions = (device_ids: number[]) => request.post<any[], any[]>('/config-versions/capture', { device_ids })

export const compareVersions = (version1: number, version2: number) =>
  request.get('/config-versions/compare', { params: { version1, version2 } })

export const rollbackVersion = (versionId: number) =>
  request.post(`/config-versions/${versionId}/rollback`)

export const getDeployChangeLogs = (params?: { task_id?: number }) =>
  request.get<any[], any[]>('/deploy/change-logs', { params })
