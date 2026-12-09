import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
// Test-only same-origin API proxy; production configuration is unchanged.
export default defineConfig({plugins:[react()],server:{host:'0.0.0.0',allowedHosts:['frontend'],proxy:{'/api':{target:'http://backend:8000',changeOrigin:true}}}})
