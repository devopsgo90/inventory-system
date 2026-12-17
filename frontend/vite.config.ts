import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

// In dev, the API is the compose stack on :8080 (nginx) or :8000 (backend).
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: process.env.VITE_API_TARGET ?? "http://127.0.0.1:8080",
        changeOrigin: true,
      },
    },
  },
  build: {
    sourcemap: true,
    rollupOptions: {
      output: {
        manualChunks: {
          vendor: ["react", "react-dom", "react-router-dom"],
          antd: ["antd", "@ant-design/icons"],
          data: ["@tanstack/react-query", "axios"],
        },
      },
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
    // This WSL host mounts full antd pages (rc-table measure effects) in
    // >5s when the 6 isolated workers contend for CPU, tripping the default
    // timeout. 15s absorbs cold-worker load without hiding real hangs.
    testTimeout: 15_000,
  },
});
