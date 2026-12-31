import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import axe from "axe-core";
import { expect, test, vi } from "vitest";

import indexHtml from "../index.html?raw";
import App from "./App.jsx";
import {
  FAILURES,
  NEXT_PICK,
  NOTE,
  NO_PICKS,
  PICK,
  failCover,
  findTitle,
  leaveAndReturnAt,
  openPage,
  prepareAnswer,
  prepareNoAnswer,
  prepareNoConnection,
  setClock,
  settle,
} from "./testHelpers.jsx";

test("shows the Song's title and artist", async () => {
  await openPage();

  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Glory Box");
  expect(within(screen.getByRole("main")).getByText("Portishead")).toBeVisible();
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

test("keeps names as they are when a browser translates the page", async () => {
  await openPage();

  const names = ["Glory Box", "Portishead", "Dummy (1994)", "Song a Day"];
  for (const name of [...names, "Spotify", "MusicBrainz"]) {
    for (const element of screen.getAllByText(name)) {
      expect(element).toHaveAttribute("translate", "no");
    }
  }
  expect(screen.getByText("Trip Hop")).not.toHaveAttribute("translate");
});

test("says nothing about listeners", async () => {
  const { container } = await openPage();

  expect(container).not.toHaveTextContent(/listeners|12,?345/i);
});

// A link's text, without the part that only screen readers are told.
function visibleName(link) {
  return link.textContent.replace(" (opens in a new tab)", "");
}

function expectCredit() {
  const credit = within(screen.getByRole("contentinfo"));
  const links = credit
    .getAllByRole("link")
    .map((link) => [visibleName(link), link.getAttribute("href")]);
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

function listeningLinks() {
  const section = screen.getByRole("region", { name: "Listen to the full song" });
  return within(section).getAllByRole("link");
}

test("links to the full Song, going straight to it on Apple Music", async () => {
  await openPage({ apple_url: "https://music.apple.com/song/1" });

  const links = listeningLinks().map((link) => [visibleName(link), link.href]);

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

  expect(screen.getByRole("link", { name: /^Apple Music/ })).toHaveAttribute(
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

test("opens every link in a new tab, and says so to screen readers", async () => {
  await openPage();

  const links = screen.getAllByRole("link");
  expect(links).toHaveLength(6);
  for (const link of links) {
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAccessibleName(/\(opens in a new tab\)$/);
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

  failCover();

  expectPlaceholder();
});

function expectMessageScreen() {
  expect(screen.queryByRole("term")).not.toBeInTheDocument();
  expect(screen.queryByText("Listen to the full song")).not.toBeInTheDocument();
  expectPlaceholder();
  expectCredit();
}

test("says that it is loading until the first answer comes", async () => {
  prepareNoAnswer();

  render(<App />);

  expect(await findTitle("Loading today’s song…")).toBeVisible();
  expectMessageScreen();
});

test("says when nothing has been picked yet", async () => {
  prepareAnswer(NO_PICKS, 503);

  render(<App />);

  expect(await findTitle("No song yet")).toBeVisible();
  expect(
    screen.getByText("The first one is on its way, so check back soon."),
  ).toBeVisible();
  expect(screen.queryByRole("button")).not.toBeInTheDocument();
  expectMessageScreen();
});

test.each(FAILURES)("offers to try again when %s", async (_, prepareFailure) => {
  prepareFailure();
  render(<App />);
  expect(await findTitle("We couldn’t load today’s song")).toBeVisible();
  expectMessageScreen();

  prepareAnswer(PICK);
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));

  expect(await findTitle("Glory Box")).toBeVisible();
  expect(screen.queryByRole("button")).not.toBeInTheDocument();
});

test("shows and announces a retry that fails at once, and keeps focus", async () => {
  prepareNoConnection();
  render(<App />);
  await findTitle("We couldn’t load today’s song");
  const button = screen.getByRole("button", { name: "Try again" });
  button.focus();

  fireEvent.click(button);
  await settle();

  expect(await findTitle("Loading today’s song…")).toBeVisible();
  expect(screen.getByRole("status")).toHaveTextContent("Loading today’s song…");
  expect(button).toHaveFocus();

  expect(await findTitle("We couldn’t load today’s song")).toBeVisible();
  expect(button).toHaveFocus();
});

test("explains an earlier Daily Pick, under its real date", async () => {
  await openPage({ date: "2026-12-28" });

  expect(screen.getByText(NOTE)).toBeVisible();
  expect(screen.getByText("28 December 2026")).toBeVisible();
});

test.each([
  ["Pacific/Kiritimati", "just before midnight", "2026-12-30T23:59:59Z", false],
  ["Pacific/Kiritimati", "just after midnight", "2026-12-31T00:00:01Z", true],
  ["Pacific/Pago_Pago", "just before midnight", "2026-12-30T23:59:59Z", false],
  ["Pacific/Pago_Pago", "just after midnight", "2026-12-31T00:00:01Z", true],
])("in %s, goes by the UTC date %s", async (timeZone, _, time, isEarlier) => {
  vi.stubEnv("TZ", timeZone);
  setClock(time);

  await openPage({ date: "2026-12-30" });

  expect(Boolean(screen.queryByText(NOTE))).toBe(isEarlier);
});

test("tells screen readers about each change", async () => {
  prepareNoConnection();
  render(<App />);
  // Changes are only announced inside an element that was already there.
  const status = screen.getByRole("status");
  expect(status).toHaveTextContent("Loading today’s song…");
  await waitFor(() =>
    expect(status).toHaveTextContent(
      "We couldn’t load today’s song. Please try again.",
    ),
  );

  prepareAnswer(PICK);
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  await waitFor(() => expect(status).toHaveTextContent("Glory Box by Portishead"));

  prepareAnswer(NEXT_PICK);
  leaveAndReturnAt("2026-12-31T00:00:01Z");
  await waitFor(() => expect(status).toHaveTextContent("Lithium by Nirvana"));
  expect(status).toBeInTheDocument();
});

test.each([
  ["a Daily Pick", "Glory Box", () => prepareAnswer({ ...PICK, explicit: true })],
  [
    "an earlier Daily Pick with no cover",
    "Glory Box",
    () => prepareAnswer({ ...PICK, date: "2026-12-28", cover_url: null }),
  ],
  [
    "the loading message",
    "Loading today’s song…",
    prepareNoAnswer,
  ],
  ["the no picks message", "No song yet", () => prepareAnswer(NO_PICKS, 503)],
  [
    "the failure message",
    "We couldn’t load today’s song",
    prepareNoConnection,
  ],
])("passes the automated accessibility check with %s", async (_, title, prepare) => {
  // The language and title come from the file the page is built from.
  const index = new DOMParser().parseFromString(indexHtml, "text/html");
  document.documentElement.lang = index.documentElement.lang;
  document.title = index.title;
  prepare();
  render(<App />);
  await findTitle(title);

  // The test browser draws nothing, so it can't judge colours.
  const results = await axe.run(document, {
    rules: { "color-contrast": { enabled: false } },
  });

  expect(results.passes).not.toHaveLength(0);
  expect(results.violations).toEqual([]);
});
