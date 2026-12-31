import "@testing-library/jest-dom/vitest";

import { cleanup } from "@testing-library/react";
import { afterEach, beforeEach, vi } from "vitest";

import indexHtml from "../index.html?raw";
import { setClock } from "./testHelpers.jsx";

// The page changes this tag, which is outside what React renders.
const themeColour = new DOMParser()
  .parseFromString(indexHtml, "text/html")
  .querySelector('meta[name="theme-color"]');

beforeEach(() => {
  document.head.replaceChildren(themeColour.cloneNode());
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
