import { act, fireEvent, render, screen } from "@testing-library/react";
import { vi } from "vitest";

import App from "./App.jsx";

// What GET /api/today answers for a Daily Pick with every detail known.
export const PICK = {
  date: "2026-12-30",
  title: "Glory Box",
  artist: "Portishead",
  album: "Dummy",
  year: 1994,
  cover_url:
    "https://coverartarchive.org/release/39a6464c-3131-41a7-b44e-cb19416678e0/front-500",
  genre: "Trip Hop",
  popularity_label: "Moderate",
  listener_count: 12345,
  explicit: false,
  apple_url: "https://music.apple.com/song/1",
  clip_url: "https://audio.example/clip.m4a",
};

export const NO_PICKS = { error: "No Daily Pick is available yet." };

export const NEXT_PICK = {
  ...PICK,
  date: "2026-12-31",
  title: "Lithium",
  artist: "Nirvana",
  cover_url: "https://coverartarchive.org/release/another/front-500",
};

export const NOTE = "Today’s song isn’t ready yet. Here’s the latest one.";

// Only dates are faked, so that waiting for the page still works.
export function setClock(time) {
  vi.useFakeTimers({ toFake: ["Date"], now: new Date(time) });
}

export function prepareAnswer(body, status = 200) {
  const fetch = vi.fn(async (address) => {
    if (address !== "/api/today") {
      throw new Error(`No answer was prepared for ${address}`);
    }
    return new Response(JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json" },
    });
  });
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

export function prepareNoConnection() {
  // What browsers do when a request can't be made.
  vi.stubGlobal("fetch", () => Promise.reject(new TypeError("Failed to fetch")));
}

export function prepareNoAnswer() {
  vi.stubGlobal("fetch", () => new Promise(() => {}));
}

// Leaves the page waiting until the test settles the promise this returns.
export function prepareLateAnswer() {
  const late = Promise.withResolvers();
  vi.stubGlobal("fetch", () => late.promise);
  return late;
}

export function findTitle(title) {
  return screen.findByRole("heading", { level: 1, name: title });
}

export async function openPage(details = {}, Page = App) {
  const pick = { ...PICK, ...details };
  prepareAnswer(pick);
  const page = render(<Page />);
  await findTitle(pick.title);
  return page;
}

// The ways that asking for today's Daily Pick can fail.
export const FAILURES = [
  ["the API fails", () => prepareAnswer("Internal Server Error", 500)],
  ["there is no connection", prepareNoConnection],
];

// The page asks for a cover a second time, without asking to read its colours.
export function failCover() {
  fireEvent.error(screen.getByRole("img"));
  fireEvent.error(screen.getByRole("img"));
}

export function setTabVisibility(state) {
  vi.spyOn(document, "visibilityState", "get").mockReturnValue(state);
  fireEvent(document, new Event("visibilitychange"));
}

export function leaveAndReturnAt(time) {
  setTabVisibility("hidden");
  setClock(time);
  setTabVisibility("visible");
}

// Gives the page time to act on anything it has been told.
export async function settle() {
  await act(() => new Promise((resolve) => setTimeout(resolve, 20)));
}
