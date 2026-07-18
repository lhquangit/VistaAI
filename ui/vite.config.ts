import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Proxy /api -> clause_layer khi tắt mock (USE_MOCK=false)
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: "http://localhost:8100",
        changeOrigin: true,
        rewrite: (p) => p.replace(/^\/api/, ""),
      },
    },
  },
});
