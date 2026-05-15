import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  build: {
    chunkSizeWarningLimit: 1400,
    rollupOptions: {
      output: {
        manualChunks(id) {
          const normalized = id.replace(/\\/g, '/');
          if (!normalized.includes('/node_modules/')) {
            return undefined;
          }
          if (
            normalized.includes('/node_modules/react/') ||
            normalized.includes('/node_modules/react-dom/') ||
            normalized.includes('/node_modules/scheduler/')
          ) {
            return 'react-vendor';
          }
          if (
            normalized.includes('/antd/') ||
            normalized.includes('/@ant-design/icons') ||
            normalized.includes('/rc-') ||
            normalized.includes('/@rc-component/') ||
            normalized.includes('/@ant-design/')
          ) {
            return 'antd';
          }
          if (normalized.includes('/dayjs/')) {
            return 'date-utils';
          }
          return undefined;
        },
      },
    },
  },
  server: {
    port: 5180,
    strictPort: true,
    proxy: {
      '/api': {
        target: process.env.VITE_API_BASE_URL || 'http://127.0.0.1:8020',
        changeOrigin: true,
      },
    },
  },
});
