import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// `--mode demo` builds a static site from saved data. Relative paths let it live at any address.
export default defineConfig(({ mode }) => ({
  plugins: [react()],
  server: { proxy: mode === "demo" ? undefined : { "/api": "http://127.0.0.1:8000" } },
  ...(mode === "demo" && { base: "./", publicDir: "demo-data", build: { outDir: "dist-demo" } }),
}));
