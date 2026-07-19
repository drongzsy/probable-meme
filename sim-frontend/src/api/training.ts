import request from './request'

// ── Lab 管理 ──────────────────────────────────────────────────────────
export function listLabs() {
  return request.get('/training/labs')
}

export function getLab(id: number) {
  return request.get(`/training/labs/${id}`)
}

export function createLab(data: {
  title: string
  description?: string
  topology_id: number
  objectives?: string[]
  scoring_rules?: Record<string, number>
  time_limit_minutes?: number
  is_sandbox?: boolean
}) {
  return request.post('/training/labs', data)
}

export function updateLab(id: number, data: Record<string, unknown>) {
  return request.put(`/training/labs/${id}`, data)
}

export function deleteLab(id: number) {
  return request.delete(`/training/labs/${id}`)
}

// ── 会话管理 ──────────────────────────────────────────────────────────
export function startSession(labId: number) {
  return request.post('/training/sessions', { lab_id: labId })
}

export function getSession(sessionId: number) {
  return request.get(`/training/sessions/${sessionId}`)
}

export function completeSession(sessionId: number) {
  return request.post(`/training/sessions/${sessionId}/complete`)
}

// ── 故障注入 ──────────────────────────────────────────────────────────
export function injectFaults(sessionId: number, faultScenario: unknown[]) {
  return request.post(`/training/sessions/${sessionId}/inject`, {
    fault_scenario: faultScenario,
  })
}

export function resolveFault(faultId: number, resolvedCorrectly: boolean) {
  return request.post(`/training/faults/${faultId}/resolve?resolved_correctly=${resolvedCorrectly}`)
}

// ── 评分 ──────────────────────────────────────────────────────────────
export function scoreSession(sessionId: number) {
  return request.post(`/training/sessions/${sessionId}/score`)
}

// ── 沙箱模式 ──────────────────────────────────────────────────────────
export function startSandbox(labId: number, faultTypes?: string[]) {
  return request.post('/training/sandbox/start', {
    lab_id: labId,
    fault_types: faultTypes,
  })
}

// ── 操作日志 ──────────────────────────────────────────────────────────
export function logOperation(sessionId: number, data: {
  lab_id: number
  action: string
  target_device?: string
  command?: string
  result?: string
  success?: boolean
  meta?: Record<string, unknown>
}) {
  return request.post(`/training/sessions/${sessionId}/log`, data)
}

export function getOperationLogs(sessionId: number) {
  return request.get(`/training/sessions/${sessionId}/logs`)
}

export function exportLogsJsonl(sessionId: number) {
  return request.get(`/training/sessions/${sessionId}/logs/jsonl`)
}

export function getTrainingHint(sessionId: number) {
  return request.get(`/training/sessions/${sessionId}/hint`)
}

export function getTrainingReport(sessionId: number) {
  return request.get(`/training/sessions/${sessionId}/report`)
}
