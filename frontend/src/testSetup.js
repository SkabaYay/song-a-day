import "@testing-library/jest-dom/vitest";

import { cleanup } from "@testing-library/react";
import { afterEach, beforeEach, vi } from "vitest";

import { setClock } from "./testHelpers.jsx";

beforeEach(() => {
  setClock("2026-12-30T12:00:00Z");
  vi.stubGlobal("fetch", (address) => {
    throw new Error(`No answer was prepared for ${address}`);
  });
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});
