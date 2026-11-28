import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [vue()],
  server: {
    // The beat server only allows Origin port 5173, so fail instead of moving to another port.
    strictPort: true,
    // The beat server checks Origin, so the browser's Origin is forwarded as is.
    proxy: { '/api': 'http://127.0.0.1:8765' },
  },
})
