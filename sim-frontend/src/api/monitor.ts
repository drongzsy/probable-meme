import request from './request'

// 监控指标
export const getDeviceMetrics = (deviceId: number, params?: { metric_type?: string; limit?: number }) =>
  request.get(`/monitor/metrics/${deviceId}`, { params })

export const triggerCollection = (topologyId: number) =>
  request.post(`/monitor/collect/${topologyId}`)

export const getMonitorStats = () =>
  request.get('/monitor/stats')

export const getMonitorTrends = (params?: { topology_id?: number; device_id?: number; metric_type?: string; limit?: number }) =>
  request.get('/monitor/trends', { params })

export const getMonitorTasks = (params?: { topology_id?: number; job_type?: string; limit?: number }) =>
  request.get('/monitor/tasks', { params })

export const runInspection = (topologyId: number) =>
  request.post(`/monitor/inspections/${topologyId}`)

// 告警
export const getAlarms = (params?: { status?: string; device_id?: number }) =>
  request.get('/alarms', { params })

export const acknowledgeAlarm = (alarmId: number) =>
  request.put(`/alarms/${alarmId}/acknowledge`)

export const closeAlarm = (alarmId: number) =>
  request.put(`/alarms/${alarmId}/close`)

// SSE流
export const createMonitorStream = () =>
  new EventSource('/api/v1/monitor/stream')
