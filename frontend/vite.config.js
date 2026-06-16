import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// 构建产物输出到后端的 static 目录，由 FastAPI 一起 serve。
// base: './' 让资源用相对路径，适配挂载在任意前缀。
export default defineConfig({
  plugins: [react()],
  base: './',
  build: { outDir: '../src/webapp/static', emptyOutDir: true },
  // 本地开发时把 /api 代理到后端，方便 npm run dev 调试
  server: { proxy: { '/api': 'http://127.0.0.1:8787' } },
})
