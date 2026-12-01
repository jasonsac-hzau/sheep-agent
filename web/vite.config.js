import { fileURLToPath, URL } from 'node:url'

import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import vueDevTools from 'vite-plugin-vue-devtools'
import tailwindcss from '@tailwindcss/vite'
import Components from 'unplugin-vue-components/vite'
import AutoImport from 'unplugin-auto-import/vite'
import { NaiveUiResolver } from 'unplugin-vue-components/resolvers'

// https://vite.dev/config/
export default defineConfig({
  plugins: [
    vue(),
    vueDevTools(),
    tailwindcss(),
    // Naive UI 按需引入：模板里写 <n-button> 即自动 import + 注册，不打包未用组件
    AutoImport({
      imports: [
        'vue',
        'vue-router',
        { 'naive-ui': ['useDialog', 'useMessage', 'useNotification', 'useLoadingBar'] },
      ],
      dts: 'src/types/auto-imports.d.ts',
    }),
    Components({
      resolvers: [NaiveUiResolver()],
      dts: 'src/types/components.d.ts',
    }),
  ],
  server: {
    host: '0.0.0.0', // 允许外部访问
    port: 5173, // 确保端口是 5173
    allowedHosts: ['u459249.nyat.app', '.u459249.nyat.app'],
    // 本地开发代理：前端同源调用 /v1、/uploads，避免跨域与硬编码地址
    proxy: {
      '/v1': { target: 'http://127.0.0.1:8000', changeOrigin: true },
      '/uploads': { target: 'http://127.0.0.1:8000', changeOrigin: true },
    },
  },
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
      // lodash-es@4.18.1 缺少内部文件(_LazyWrapper.js)，别名到 lodash CJS 版本
      'lodash-es': 'lodash',
    },
  },
  build: {
    chunkSizeWarningLimit: 600,
    rollupOptions: {
      output: {
        // 把体量最大且长期稳定的依赖拆成独立 chunk，利于浏览器长缓存
        manualChunks(id) {
          if (!id.includes('node_modules')) return
          if (id.includes('naive-ui') || id.includes('vueuc') || id.includes('seemly')) {
            return 'vendor-naive'
          }
          if (id.includes('markdown-it') || id.includes('mdurl') || id.includes('linkify-it') || id.includes('punycode') || id.includes('uc.micro')) {
            return 'vendor-md'
          }
          if (id.includes('/vue/') || id.includes('vue-router') || id.includes('@vue/') || id.includes('pinia')) {
            return 'vendor-vue'
          }
          return 'vendor'
        },
      },
    },
  },
})
