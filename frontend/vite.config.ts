import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5175,
    strictPort: true,
    proxy: {
      "/api": "http://127.0.0.1:8002",
      "/v1": "http://127.0.0.1:8002",
      "/metrics": "http://127.0.0.1:8002",
    },
  },
});
