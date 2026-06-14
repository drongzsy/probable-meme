import request from './request'

export const generateCLI = (data: { natural_language: string; device_model?: string }) =>
  request.post('/ai/generate-cli', data)

export const reviewConfig = (data: { config_text: string; device_model?: string }) =>
  request.post('/ai/review-config', data)

export const askKnowledge = (data: { question: string; kb_id?: string; top_k?: number }) =>
  request.post('/ai/ask', data)
