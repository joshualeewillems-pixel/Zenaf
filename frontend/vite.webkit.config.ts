import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import svgr from 'vite-plugin-svgr'

export default defineConfig({
  plugins: [react(), svgr()],
  resolve: {
    alias: [
      {
        find: /.*\/chat\/CouncilChat$/,
        replacement: '/src/campaign-board/webkit-chat-stub.tsx',
      },
      {
        find: /.*\/campaign-board\/boardPreload$/,
        replacement: '/src/campaign-board/webkit-preload-stub.ts',
      },
    ],
  },
  server: { host: '127.0.0.1', port: 5199, strictPort: true },
})
