/// <reference types="vitest/config" />
import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";
import path from "node:path";
import fs from "node:fs";

// Absolute path to the shared ../data directory (the Python build writes the
// precomputed JSON there). The frontend fetches these files at runtime.
const rootDir = path.dirname(fileURLToPath(import.meta.url));
const DATA_DIR = path.resolve(rootDir, "..", "data");

/**
 * Small helper plugin so the frontend can read the shared ../data/*.json:
 *  - in `vite dev`, it serves files under the /data/ URL from ../data;
 *  - in `vite build`, it copies ../data into the static bundle as dist/data,
 *    so the deployed site is fully self-contained (no server needed).
 */
function sharedDataPlugin() {
  return {
    name: "shared-data",
    configureServer(server: any) {
      server.middlewares.use("/data", (req: any, res: any, next: any) => {
        const rel = decodeURIComponent((req.url || "/").split("?")[0]);
        const filePath = path.join(DATA_DIR, rel);
        if (filePath.startsWith(DATA_DIR) && fs.existsSync(filePath) && fs.statSync(filePath).isFile()) {
          res.setHeader("Content-Type", "application/json");
          fs.createReadStream(filePath).pipe(res);
        } else {
          next();
        }
      });
    },
    closeBundle() {
      // Copy the shared JSON into the build output so `dist/` is self-contained.
      if (!fs.existsSync(DATA_DIR)) return;
      const outDir = path.resolve(rootDir, "dist", "data");
      fs.mkdirSync(outDir, { recursive: true });
      for (const file of fs.readdirSync(DATA_DIR)) {
        if (file.endsWith(".json")) {
          fs.copyFileSync(path.join(DATA_DIR, file), path.join(outDir, file));
        }
      }
    },
  };
}

// https://vitejs.dev/config/
export default defineConfig({
  // Relative base so the static bundle works from any host path (e.g. GitHub Pages).
  base: "./",
  plugins: [react(), sharedDataPlugin()],
  build: {
    outDir: "dist",
  },
  test: {
    globals: true,
    environment: "jsdom",
    setupFiles: "./src/test/setup.ts",
    css: false,
  },
});
