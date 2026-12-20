import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// "/api/..." calls from the browser are forwarded to the FastAPI backend
export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    port: 5173,
    proxy: { "/api": process.env.VITE_API_TARGET || "http://localhost:8000" },
  },
});
