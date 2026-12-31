import { act, fireEvent, render, screen, within } from "@testing-library/react";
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

test.each([
  ["a cover", PICK],
  ["a placeholder", { cover_url: null }],
])("passes the automated accessibility check with %s", async (_, details) => {
  await openPage({ ...details, explicit: true });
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

function listeningLinks() {
  const section = screen.getByRole("region", { name: "Listen to the full song" });
  return within(section).getAllByRole("link");
}

test("links to the full Song, going straight to it on Apple Music", async () => {
  await openPage({ apple_url: "https://music.apple.com/song/1" });

  const links = listeningLinks().map((link) => [link.textContent, link.href]);

  expect(links).toEqual([
    ["Spotify", "https://open.spotify.com/search/Portishead%20Glory%20Box"],
    [
      "YouTube",
      "https://www.youtube.com/results?search_query=Portishead%20Glory%20Box",
    ],
    ["Apple Music", "https://music.apple.com/song/1"],
  ]);
});

test("searches Apple Music when there is no matched Song", async () => {
  await openPage({ apple_url: null });

  expect(screen.getByRole("link", { name: "Apple Music" })).toHaveAttribute(
    "href",
    "https://music.apple.com/search?term=Portishead%20Glory%20Box",
  );
});

test("searches for the whole of an awkward title", async () => {
  await openPage({
    artist: "AC/DC & Beyoncé",
    title: "What? 100% #1 + You're",
    apple_url: null,
  });

  const [spotify, youtube, apple] = listeningLinks().map((link) => new URL(link.href));

  const search = "AC/DC & Beyoncé What? 100% #1 + You're";
  expect(decodeURIComponent(spotify.pathname)).toBe(`/search/${search}`);
  expect(spotify.pathname.split("/")).toHaveLength(3);
  expect(youtube.searchParams.get("search_query")).toBe(search);
  expect(apple.searchParams.get("term")).toBe(search);
  expect([spotify.hash, youtube.hash, apple.hash]).toEqual(["", "", ""]);
});

test("opens links in the same tab", async () => {
  await openPage();

  for (const link of screen.getAllByRole("link")) {
    expect(link).not.toHaveAttribute("target");
  }
});

test("shows the cover with a description", async () => {
  await openPage();

  const cover = screen.getByRole("img", { name: "Cover of Dummy" });

  expect(cover).toHaveAttribute("src", PICK.cover_url);
  expect(screen.queryByTestId("placeholder")).not.toBeInTheDocument();
});

test("describes the cover of an unknown album", async () => {
  await openPage({ album: null });

  expect(screen.getByRole("img", { name: "Album cover" })).toBeVisible();
});

function expectPlaceholder() {
  expect(screen.getByTestId("placeholder")).toBeVisible();
  // Screen readers aren't told of a cover, because there isn't one.
  expect(screen.queryByRole("img")).not.toBeInTheDocument();
}

test("shows a placeholder when there is no cover", async () => {
  await openPage({ cover_url: null });

  expectPlaceholder();
});

test("shows a placeholder when the cover fails to load", async () => {
  await openPage();

  fireEvent.error(screen.getByRole("img"));

  expectPlaceholder();
});
