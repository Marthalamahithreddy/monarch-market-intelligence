import react from "@vitejs/plugin-react";
import { createServer, defineConfig, type Plugin } from "vite";
import { DEFAULT_LOOK, themeCss } from "./src/theme/engine";

/** Where the public website is. Search engines and shared links need whole addresses. */
const ADDRESS = "https://marthalamahithreddy.github.io/monarch-market-intelligence/";
const TITLE = "Monarch Market Intelligence (MMI): free US stock research";
const ABOUT = "See how large US companies earn their money, when their debt is due and what changed in their reports. Get the free app with live prices and your own portfolio.";

/** What search engines and shared links show. The app on the user's own computer needs none of it. */
const forTheWeb: Plugin = {
  name: "for-the-web",
  transformIndexHtml: () => {
    const said = { title: TITLE, description: ABOUT, type: "website", url: ADDRESS, image: `${ADDRESS}share.png` };
    const more = { "image:width": "1200", "image:height": "630", "image:alt": "The market map of Monarch Market Intelligence" };
    return [
      { tag: "link", attrs: { rel: "canonical", href: ADDRESS }, injectTo: "head" },
      { tag: "link", attrs: { rel: "icon", type: "image/png", sizes: "96x96", href: "./icon-96.png" }, injectTo: "head" },
      { tag: "link", attrs: { rel: "apple-touch-icon", href: "./icon-180.png" }, injectTo: "head" },
      { tag: "meta", attrs: { name: "twitter:card", content: "summary_large_image" }, injectTo: "head" },
      ...Object.entries({ ...said, ...more }).map(([name, content]) => ({
        tag: "meta",
        attrs: { property: `og:${name}`, content },
        injectTo: "head" as const,
      })),
    ];
  },
};

/** Needs a browser, and would do nothing on a page without a script. */
const ONLY_LIVE: Plugin = {
  name: "only-live",
  enforce: "pre",
  load: (id) => id.match(/\/components\/(Help|Segments)\.tsx$/) && `export const ${id.match(/(\w+)\.tsx$/)![1]} = () => null;`,
};

/** A page for each company that search engines can read. They are made from the saved data, so they are not kept in the project. */
const companyPages: Plugin = {
  name: "company-pages",
  enforce: "post",
  async generateBundle(_, bundle) {
    const index = bundle["index.html"];
    if (index?.type !== "asset") return;
    const server = await createServer({
      configFile: false,
      mode: "site",
      appType: "custom",
      logLevel: "error",
      plugins: [ONLY_LIVE],
      server: { middlewareMode: true, ws: false, watch: null },
      optimizeDeps: { noDiscovery: true },
    });
    try {
      const { files } = await server.ssrLoadModule("/src/site/still.tsx");
      for (const [fileName, source] of Object.entries<string>(files(String(index.source), ADDRESS))) this.emitFile({ type: "asset", fileName, source });
    } finally {
      await server.close();
    }
  },
};

/** Writes the default colours into the page, so that they are defined only once, in the theme engine. */
const defaultLook: Plugin = {
  name: "default-look",
  transformIndexHtml: () => [
    { tag: "meta", attrs: { charset: "utf-8" }, injectTo: "head-prepend" }, // must come within the first 1,024 bytes
    { tag: "style", attrs: { id: "look" }, children: themeCss(DEFAULT_LOOK), injectTo: "head-prepend" },
  ],
};

// `--mode site` builds the public website from saved data. Relative paths let it live at any address.
export default defineConfig(({ mode }) => ({
  plugins: [react(), defaultLook, ...(mode === "site" ? [forTheWeb, companyPages] : [])],
  server: { proxy: mode === "site" ? undefined : { "/api": "http://127.0.0.1:8000" } },
  ...(mode === "site" && { base: "./", publicDir: "site-data", build: { outDir: "dist-site" } }),
}));
