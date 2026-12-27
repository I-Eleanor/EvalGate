import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  appType: 'mpa', // Hash routes need only index.html. Keep unknown paths as 404.
  build: {
    rolldownOptions: {
      output: {
        codeSplitting: {
          groups: [{ name: 'react', test: /node_modules[\\/](react|react-dom|scheduler)[\\/]/ }],
        },
      },
    },
  },
  server: {
    host: '127.0.0.1', strictPort: true,
    proxy: {
      '^/api/v1/[a-zA-Z0-9/-]+(?:[?].*)?$': 'http://127.0.0.1:' + (process.env.JAVA_PORT || '8080'),
    },
  },
})
