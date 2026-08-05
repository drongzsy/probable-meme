import request from './request'

export const generateCLI = (data: { natural_language: string; device_model?: string }) =>
  request.post('/ai/generate-cli', data)

export const generateAndValidate = (data: { natural_language: string; device_model?: string }) =>
  request.post('/ai/generate-and-validate', data)

export const generateConfigPlan = (data: { natural_language: string; devices: Array<{ device_id: number; hostname: string; role?: string }> }) =>
  request.post('/ai/config-plans', data)

export const reviewConfig = (data: { config_text: string; device_model?: string }) =>
  request.post('/ai/review-config', data)

export const askKnowledge = (data: { question: string; kb_id?: string; top_k?: number }) =>
  request.post('/ai/ask', data)

export const generateReport = (data: { title: string; source_text: string; context?: string }) =>
  request.post('/ai/report', data)

export const coachTraining = (data: {
  goal: string
  scenario: string
  current_step?: string
  history?: string
}) => request.post('/ai/coach', data)
