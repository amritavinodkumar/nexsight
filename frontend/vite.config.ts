import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    host: true,
    proxy: { "/api": { target: process.env.NEXSIGHT_API ?? "http://localhost:8000", changeOrigin: false } },
  },
  build: { chunkSizeWarningLimit: 1200 },
});
