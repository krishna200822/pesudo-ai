import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    proxy: {
      '/openapi.json': 'http://127.0.0.1:8000',
      '/api/v1': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
        configure: proxy => proxy.on('proxyReq', (outgoing, incoming) => {
          const origin = incoming.headers.origin;
          if (origin === 'http://127.0.0.1:5173' || origin === 'http://localhost:5173') {
            outgoing.setHeader('Origin', 'http://127.0.0.1:8000');
          }
        }),
      },
    },
  },
});
