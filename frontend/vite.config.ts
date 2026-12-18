import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { "/auth": "http://127.0.0.1:8000", "/incidents": "http://127.0.0.1:8000", "/knowledge": "http://127.0.0.1:8000", "/evaluation": "http://127.0.0.1:8000", "/observability": "http://127.0.0.1:8000" } }
});
