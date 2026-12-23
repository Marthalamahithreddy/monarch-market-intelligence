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

// `--mode site` builds the public website from saved data. Relative paths let it live at any address.
export default defineConfig(({ mode }) => ({
  plugins: [react(), defaultLook],
  server: { proxy: mode === "site" ? undefined : { "/api": "http://127.0.0.1:8000" } },
  ...(mode === "site" && { base: "./", publicDir: "site-data", build: { outDir: "dist-site" } }),
}));
