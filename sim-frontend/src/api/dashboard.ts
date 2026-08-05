import request from './request'

export interface DashboardNode {
  id: number
  hostname: string
  status: string
  device_type: string
  network_role: string
}

export interface DashboardLink {
  id: number
  source_device_id: number
  source_interface: string
  target_device_id: number
  target_interface: string
  status: string
}

export interface DashboardTask {
  id: number
  kind: string
  name: string
  status: string
  progress: number
  device_name?: string
  high_risk: boolean
  has_diff: boolean
  created_at: string
}

export interface DashboardSummary {
  generated_at: string
  environment_name: string
  environment_status: string
  devices: { total: number; online: number; ssh_reachable: number; offline: number; maintenance: number; unknown: number }
  topology: null | {
    id: number
    name: string
    status: string
    device_count: number
    link_count: number
    nodes: DashboardNode[]
    links: DashboardLink[]
    published_positions: Record<string, { x: number; y: number }>
  }
  tasks: { active: number; pending: number; failed: number; with_diff: number; items: DashboardTask[] }
  alarms: {
    active: number
    critical: number
    items: Array<{
      id: number
      device_id: number
      device_name: string
      severity: string
      message: string
      status: string
      fired_at: string
    }>
  }
  services: {
    database: { status: string }
    llm: { status: string; provider?: string; model?: string }
    knowledge: { status: string }
  }
  risks: {
    pending_approval: number
    items: Array<{ level: string; title: string; detail: string; recommendation: string; route: string }>
  }
  activity: Array<{ id: number; module: string; action: string; result: string; created_at: string }>
}

export const getDashboardSummary = () => request.get<DashboardSummary, DashboardSummary>('/dashboard/summary')
