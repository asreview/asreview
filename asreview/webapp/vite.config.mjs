import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import react from "@vitejs/plugin-react";
import { defineConfig, normalizePath } from "vite";

const srcDir = normalizePath(
  path.join(path.dirname(fileURLToPath(import.meta.url)), "src"),
);

// Resolve imports such as `import App from "App"` or `from "Components"`
// against src/, as the `baseUrl` in jsconfig.json does for editors. Only
// imports from the app's own code that name an entry in src/ are resolved.
function srcBaseUrl() {
  const entries = new Set(
    fs
      .readdirSync(srcDir)
      .flatMap((name) => [name, name.replace(/\.jsx?$/, "")]),
  );
  return {
    name: "asreview:src-base-url",
    enforce: "pre",
    resolveId(source, importer, options) {
      if (
        !importer ||
        !normalizePath(importer).startsWith(`${srcDir}/`) ||
        !entries.has(source.split("/")[0])
      ) {
        return null;
      }
      return this.resolve(`${srcDir}/${source}`, importer, {
        ...options,
        skipSelf: true,
      });
    },
  };
}

export default defineConfig({
  plugins: [srcBaseUrl(), react()],

  // Keep the REACT_APP_ prefix: .env.production fills the %REACT_APP_*%
  // placeholders in index.html with Jinja expressions that Flask renders.
  envPrefix: "REACT_APP_",

  server: {
    // The Flask debug server allows CORS from port 3000 only.
    port: 3000,
    strictPort: true,
    open: true,
  },

  build: {
    outDir: "build",
    // Flask serves build/static and the Python package includes
    // build/static/*/*, so keep the js/css/media layout.
    rolldownOptions: {
      output: {
        entryFileNames: "static/js/[name].[hash].js",
        chunkFileNames: "static/js/[name].[hash].chunk.js",
        assetFileNames: (assetInfo) =>
          (assetInfo.names ?? []).some((name) => name.endsWith(".css"))
            ? "static/css/[name].[hash][extname]"
            : "static/media/[name].[hash][extname]",
      },
    },
    // Keep fonts as files: inlined into the CSS, every unicode-range subset
    // would be downloaded instead of only the ones a page needs.
    assetsInlineLimit: (filePath) =>
      /\.(woff2?|ttf|otf|eot)$/.test(filePath) ? false : undefined,
    chunkSizeWarningLimit: 2000,
  },

  test: {
    environment: "happy-dom",
    include: ["src/**/*.test.{js,jsx}"],
  },
});
