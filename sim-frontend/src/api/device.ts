import request from './request'

export const getDevices = (params?: { topology_id?: number; status?: string }) =>
  request.get('/devices', { params })

export const getDevice = (id: number) => request.get(`/devices/${id}`)

export const createDevice = (data: any) => request.post('/devices', data)

export const updateDevice = (id: number, data: any) => request.put(`/devices/${id}`, data)

export const deleteDevice = (id: number) => request.delete(`/devices/${id}`)

export const getTopologies = () => request.get('/topologies')

export const createTopology = (data: any) => request.post('/topologies', data)

export const getTopologyLinks = (topologyId: number) => request.get(`/topologies/${topologyId}/links`)

export const discoverTopologyLinks = (topologyId: number) => request.post(`/topologies/${topologyId}/discover`)
