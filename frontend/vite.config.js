import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Запити /api проксуються на backend: у Docker — http://backend:8000, локально — http://localhost:8000
const apiTarget = process.env.VITE_API_PROXY || "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    // На Windows зміни файлів у змонтованій теці Docker потребують опитування
    watch: { usePolling: true },
    proxy: {
      "/api": { target: apiTarget, changeOrigin: true },
    },
  },
});
