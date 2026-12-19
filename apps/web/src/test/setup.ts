import "@testing-library/jest-dom/vitest";

import { cleanup } from "@testing-library/react";
import { afterAll, afterEach, beforeAll, vi } from "vitest";

import { server } from "./server";

beforeAll(() => {
  // Any request a test did not plan for is a mistake.
  server.listen({ onUnhandledFrame: "error" });
  // jsdom does not implement scrolling.
  window.scrollTo = vi.fn();
});

afterEach(() => {
  cleanup();
  server.resetHandlers();
  vi.useRealTimers();
});

afterAll(() => {
  server.close();
});
