import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const BACKEND_URL = "http://127.0.0.1:8787";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    proxy: {
      "/find": {
        target: BACKEND_URL,
        changeOrigin: true,
      },
      "/inspect": {
        target: BACKEND_URL,
        changeOrigin: true,
      },
      "/open": {
        target: BACKEND_URL,
        changeOrigin: true,
      },
    },
  },
});
