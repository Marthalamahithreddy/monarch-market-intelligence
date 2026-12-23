import react from "@vitejs/plugin-react";
import { defineConfig, type Plugin } from "vite";
import { DEFAULT_LOOK, themeCss } from "./src/theme/engine";

/** Writes the default colours into the page, so that they are defined only once, in the theme engine. */
const defaultLook: Plugin = {
  name: "default-look",
  transformIndexHtml: () => [
    { tag: "style", attrs: { id: "look" }, children: themeCss(DEFAULT_LOOK), injectTo: "head-prepend" },
  ],
};

// `--mode demo` builds a static site from saved data. Relative paths let it live at any address.
export default defineConfig(({ mode }) => ({
  plugins: [react(), defaultLook],
  server: { proxy: mode === "demo" ? undefined : { "/api": "http://127.0.0.1:8000" } },
  ...(mode === "demo" && { base: "./", publicDir: "demo-data", build: { outDir: "dist-demo" } }),
}));
