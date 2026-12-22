import axios from 'axios'

const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000',
})

export function createMatchWebSocketUrl(matchId, since = 0) {
  const configuredBase =
    import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'
  const websocketBase = configuredBase.replace(/^http/, 'ws')
  return `${websocketBase}/ws?matchId=${encodeURIComponent(matchId)}&since=${since}`
}

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('krikbuzz_token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

export default api
