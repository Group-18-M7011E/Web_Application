import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    // Local development: forward API calls to the Flask dev servers (flask --app app run -p <port>).
    // Port 5001 because macOS AirPlay occupies 5000. 127.0.0.1 instead of localhost, because
    // "localhost" can resolve to IPv6 (::1), where Flask's dev server does not listen.
    proxy: {
      '/api/users': 'http://127.0.0.1:5001',
      '/api/workouts': 'http://127.0.0.1:5002',
      '/api/challenges': 'http://127.0.0.1:5002',
    },
  },
})
