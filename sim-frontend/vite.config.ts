import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import path from 'path'

export default defineConfig({
  plugins: [
    vue(),
    process.env.TRACE_BUILD === '1' && {
      name: 'trace-build-transform',
      transform(_code, id) {
        if (
          !id.includes('node_modules') ||
          id.includes('element-plus') ||
          id.includes('vue-router') ||
          id.includes('/pinia/') ||
          id.includes('/vue/')
        ) {
          console.log(`[trace-build] ${id}`)
        }
        return null
      },
    },
  ].filter(Boolean),
  resolve: {
    alias: {
      '@': path.resolve(__dirname, 'src'),
    },
  },
  server: {
    port: 3000,
    proxy: {
      '/api/v1/ws': { target: 'ws://127.0.0.1:8000', ws: true },
      '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true },
      '/ws': { target: 'ws://127.0.0.1:8000', ws: true }
    }
  },
  build: {
    minify: false,
    cssMinify: false,
    reportCompressedSize: false,
  }
})
