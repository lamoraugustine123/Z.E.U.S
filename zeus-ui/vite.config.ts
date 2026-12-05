import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tauri from "@tauri-apps/cli/vite";

export default defineConfig({
  plugins: [react(), tauri()],
  clearScreen: false,
  server: {
    port: 5173,
    strictPort: true,
  },
  build: {
    outDir: "../src-tauri/gen/dist",
    emptyOutDir: true,
  },
});
