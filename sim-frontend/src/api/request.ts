import axios from 'axios'
import { ElMessage } from 'element-plus/es/components/message/index'

const request = axios.create({
  baseURL: '/api/v1',
  timeout: 120000,
})

// 请求拦截器
request.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('token')
    if (token) {
      config.headers.Authorization = `Bearer ${token}`
    }
    return config
  },
  (error) => Promise.reject(error)
)

// 响应拦截器
request.interceptors.response.use(
  (response) => response.data,
  (error) => {
    const status = error.response?.status
    const message = error.response?.data?.detail || '请求失败'

    if (status === 401) {
      localStorage.removeItem('token')
      window.location.href = '/login'
    } else if (status === 403) {
      ElMessage.error('权限不足')
    } else {
      ElMessage.error(message)
    }

    return Promise.reject(error)
  }
)

export default request
