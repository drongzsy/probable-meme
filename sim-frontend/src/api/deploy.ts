import request from './request'

// 配置下发
export const createDeploy = (data: {
  device_ids: number[]
  config_content: string
  template_id?: number
  change_level?: string
  engine?: string
}) => request.post('/deploy', data)

export const getDeployTasks = (params?: { status?: string }) =>
  request.get('/deploy/tasks', { params })

export const getDeployTask = (taskId: number) =>
  request.get(`/deploy/tasks/${taskId}`)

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

// 配置版本
export const getConfigVersions = (params?: { device_id?: number }) =>
  request.get('/config-versions', { params })

export const compareVersions = (version1: number, version2: number) =>
  request.get('/config-versions/compare', { params: { version1, version2 } })

export const rollbackVersion = (versionId: number) =>
  request.post(`/config-versions/${versionId}/rollback`)
