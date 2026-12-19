import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
  test: {
    environment: "jsdom",
    setupFiles: "src/test/setup.ts",
    // Dates are shown in the reader's time zone, so tests need a fixed one.
    env: { TZ: "UTC" },
  },
});
