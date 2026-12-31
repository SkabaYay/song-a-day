import { act, render, screen, within } from "@testing-library/react";
import axe from "axe-core";
import { expect, test, vi } from "vitest";

import indexHtml from "../index.html?raw";
import App from "./App.jsx";

// What GET /api/today answers for a Daily Pick with every detail known.
const PICK = {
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

function prepareAnswer(body, status = 200) {
  vi.stubGlobal("fetch", async (address) => {
    if (address !== "/api/today") {
      throw new Error(`No answer was prepared for ${address}`);
    }
    return new Response(JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json" },
    });
  });
}

async function openPage(details = {}, Page = App) {
  prepareAnswer({ ...PICK, ...details });
  const page = render(<Page />);
  await screen.findByRole("heading", { level: 1 });
  return page;
}

test("shows the Song's title and artist", async () => {
  await openPage();

  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Glory Box");
  expect(screen.getByText("Portishead")).toBeVisible();
});

test.each(["Pacific/Kiritimati", "Pacific/Pago_Pago"])(
  "shows the Daily Pick's own date in %s",
  async (timeZone) => {
    vi.stubEnv("TZ", timeZone);
    // These places are 14 hours ahead of UTC and 11 behind.
    expect(Math.abs(new Date().getTimezoneOffset())).toBeGreaterThan(600);

    // Load the page again, since a Visitor's time zone is set before it loads.
    vi.resetModules();
    const { default: Page } = await import("./App.jsx");
    await openPage({ date: "2026-12-30" }, Page);

    expect(screen.getByText("30 December 2026")).toBeVisible();
  },
);

// Each fact's label, with the value beside it.
function facts() {
  return Object.fromEntries(
    screen
      .getAllByRole("term")
      .map((term) => [term.textContent, term.nextElementSibling.textContent]),
  );
}

test("shows the album with its year, the Genre and the Popularity Label", async () => {
  await openPage();

  expect(facts()).toEqual({
    Album: "Dummy (1994)",
    Genre: "Trip Hop",
    Popularity: "Moderate",
  });
});

test("leaves out an unknown year", async () => {
  await openPage({ year: null });

  expect(facts().Album).toBe("Dummy");
});

test("leaves out an unknown album, and the year with it", async () => {
  const { container } = await openPage({ album: null });

  expect(facts()).toEqual({ Genre: "Trip Hop", Popularity: "Moderate" });
  expect(container).not.toHaveTextContent("1994");
});

test("labels a Song that is known to be explicit", async () => {
  await openPage({ explicit: true });

  expect(screen.getByText("Explicit")).toBeVisible();
});

test.each([false, null])("shows no label when explicit is %s", async (explicit) => {
  const { container } = await openPage({ explicit });

  expect(container).not.toHaveTextContent(/explicit/i);
});

test("says nothing about listeners", async () => {
  const { container } = await openPage();

  expect(container).not.toHaveTextContent(/listeners|12,?345/i);
});

function expectCredit() {
  const credit = within(screen.getByRole("contentinfo"));
  const links = credit
    .getAllByRole("link")
    .map((link) => [link.textContent, link.getAttribute("href")]);
  expect(links).toEqual([
    ["MusicBrainz", "https://musicbrainz.org/"],
    ["ListenBrainz", "https://listenbrainz.org/"],
    ["Cover Art Archive", "https://coverartarchive.org/"],
  ]);
}

test("credits the sources", async () => {
  await openPage();

  expectCredit();
});

test("credits the sources when there is no Daily Pick", async () => {
  prepareAnswer({ error: "No Daily Pick is available yet." }, 503);
  render(<App />);
  // Give the page time to receive the answer.
  await act(() => new Promise((resolve) => setTimeout(resolve, 20)));

  expectCredit();
  expect(screen.queryByRole("heading", { level: 1 })).not.toBeInTheDocument();
});

test("passes the automated accessibility check", async () => {
  await openPage({ explicit: true });
  // The language and title come from the file the page is built from.
  const index = new DOMParser().parseFromString(indexHtml, "text/html");
  document.documentElement.lang = index.documentElement.lang;
  document.title = index.title;

  // The test browser draws nothing, so it can't judge colours.
  const results = await axe.run(document, {
    rules: { "color-contrast": { enabled: false } },
  });

  expect(results.passes).not.toHaveLength(0);
  expect(results.violations).toEqual([]);
});
