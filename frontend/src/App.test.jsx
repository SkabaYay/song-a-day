import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import axe from "axe-core";
import { beforeEach, expect, test, vi } from "vitest";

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

const NO_PICKS = { error: "No Daily Pick is available yet." };

beforeEach(() => {
  setClock("2026-12-30T12:00:00Z");
});

// Only dates are faked, so that waiting for the page still works.
function setClock(time) {
  vi.useFakeTimers({ toFake: ["Date"], now: new Date(time) });
}

function prepareAnswer(body, status = 200) {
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

function prepareNoConnection() {
  // What browsers do when a request can't be made.
  vi.stubGlobal("fetch", () => Promise.reject(new TypeError("Failed to fetch")));
}

function prepareNoAnswer() {
  vi.stubGlobal("fetch", () => new Promise(() => {}));
}

// Leaves the page waiting until the test settles the promise this returns.
function prepareLateAnswer() {
  const late = Promise.withResolvers();
  vi.stubGlobal("fetch", () => late.promise);
  return late;
}

function findTitle(title) {
  return screen.findByRole("heading", { level: 1, name: title });
}

async function openPage(details = {}, Page = App) {
  const pick = { ...PICK, ...details };
  prepareAnswer(pick);
  const page = render(<Page />);
  await findTitle(pick.title);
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

// The page asks for a cover a second time, without asking to read its colours.
function failCover() {
  fireEvent.error(screen.getByRole("img"));
  fireEvent.error(screen.getByRole("img"));
}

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

  expect(await findTitle("Loading today’s song")).toBeVisible();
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

test.each([
  ["the API fails", () => prepareAnswer("Internal Server Error", 500)],
  ["there is no connection", prepareNoConnection],
])("offers to try again when %s", async (_, prepareFailure) => {
  prepareFailure();
  render(<App />);
  expect(await findTitle("We couldn’t load today’s song")).toBeVisible();
  expectMessageScreen();

  prepareAnswer(PICK);
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));

  expect(await findTitle("Glory Box")).toBeVisible();
  expect(screen.queryByRole("button")).not.toBeInTheDocument();
});

const NOTE = "Today’s song isn’t ready yet. Here’s the latest one.";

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

function setTabVisibility(state) {
  vi.spyOn(document, "visibilityState", "get").mockReturnValue(state);
  fireEvent(document, new Event("visibilitychange"));
}

function leaveAndReturnAt(time) {
  setTabVisibility("hidden");
  setClock(time);
  setTabVisibility("visible");
}

// Gives the page time to act on anything it has been told.
async function settle() {
  await act(() => new Promise((resolve) => setTimeout(resolve, 20)));
}

const NEXT_PICK = {
  ...PICK,
  date: "2026-12-31",
  title: "Lithium",
  artist: "Nirvana",
  cover_url: "https://coverartarchive.org/release/another/front-500",
};

test("shows the new Daily Pick on returning after midnight UTC", async () => {
  setClock("2026-12-30T23:59:59Z");
  await openPage();
  // The old cover's failure must not hide the new one.
  failCover();

  prepareAnswer(NEXT_PICK);
  leaveAndReturnAt("2026-12-31T00:00:01Z");

  expect(await findTitle("Lithium")).toBeVisible();
  expect(screen.getByText("31 December 2026")).toBeVisible();
  expect(screen.getByRole("img")).toHaveAttribute("src", NEXT_PICK.cover_url);
  expect(screen.queryByText("Glory Box")).not.toBeInTheDocument();
});

test("keeps showing the old Song while asking for the new one", async () => {
  await openPage();

  prepareNoAnswer();
  leaveAndReturnAt("2026-12-31T00:00:01Z");
  await settle();

  expect(await findTitle("Glory Box")).toBeVisible();
});

test("asks for nothing on returning on the same UTC date", async () => {
  vi.stubEnv("TZ", "Pacific/Kiritimati");
  // Midnight passes in Kiritimati while the Visitor is away, but not in UTC.
  setClock("2026-12-30T09:59:00Z");
  await openPage();
  const fetch = prepareAnswer(NEXT_PICK);

  leaveAndReturnAt("2026-12-30T23:59:59Z");
  await settle();

  expect(fetch).not.toHaveBeenCalled();
});

test.each([
  ["an earlier Daily Pick", "Glory Box", { ...PICK, date: "2026-12-29" }, 200],
  ["that nothing has been picked", "No song yet", NO_PICKS, 503],
])("asks on every return while showing %s", async (_, title, body, status) => {
  prepareAnswer(body, status);
  render(<App />);
  await findTitle(title);

  // Still the same UTC date, and today's isn't ready the first time.
  leaveAndReturnAt("2026-12-30T13:00:00Z");
  await settle();
  expect(await findTitle(title)).toBeVisible();

  prepareAnswer({ ...PICK, title: "Lithium" });
  leaveAndReturnAt("2026-12-30T14:00:00Z");
  expect(await findTitle("Lithium")).toBeVisible();
});

test("asks only once after midnight", async () => {
  await openPage();
  const fetch = prepareAnswer(NEXT_PICK);

  leaveAndReturnAt("2026-12-31T08:00:00Z");
  await findTitle("Lithium");
  leaveAndReturnAt("2026-12-31T09:00:00Z");
  await settle();

  expect(fetch).toHaveBeenCalledTimes(1);
});

test("never asks while the Visitor is looking or away", async () => {
  // Fake every timer, so that any the page had set would go off.
  vi.useFakeTimers({
    shouldAdvanceTime: true,
    now: new Date("2026-12-30T23:59:00Z"),
  });
  await openPage();
  const fetch = prepareAnswer(NEXT_PICK);

  act(() => vi.advanceTimersByTime(2 * 60 * 60 * 1000));
  setTabVisibility("hidden");
  act(() => vi.advanceTimersByTime(2 * 60 * 60 * 1000));

  expect(fetch).not.toHaveBeenCalled();
});

test.each([
  ["the API fails", () => prepareAnswer("Internal Server Error", 500)],
  ["there is no connection", prepareNoConnection],
  ["the API has no Daily Pick", () => prepareAnswer(NO_PICKS, 503)],
])("keeps the Song when %s, and asks on the next return", async (_, prepareFailure) => {
  await openPage();

  prepareFailure();
  leaveAndReturnAt("2026-12-31T08:00:00Z");
  await settle();
  expect(await findTitle("Glory Box")).toBeVisible();

  prepareAnswer(NEXT_PICK);
  leaveAndReturnAt("2026-12-31T09:00:00Z");
  expect(await findTitle("Lithium")).toBeVisible();
});

test("replaces the failure message on returning after midnight UTC", async () => {
  prepareNoConnection();
  render(<App />);
  await findTitle("We couldn’t load today’s song");

  prepareAnswer(NEXT_PICK);
  leaveAndReturnAt("2026-12-31T00:00:01Z");

  expect(await findTitle("Lithium")).toBeVisible();
});

test("shows a late Daily Pick when a newer request has failed", async () => {
  const late = prepareLateAnswer();
  render(<App />);
  await findTitle("Loading today’s song");

  prepareNoConnection();
  leaveAndReturnAt("2026-12-31T00:00:01Z");
  await findTitle("We couldn’t load today’s song");
  late.resolve(new Response(JSON.stringify(PICK)));

  expect(await findTitle("Glory Box")).toBeVisible();
});

test("ignores an old failure that arrives after a newer answer", async () => {
  prepareAnswer(NO_PICKS, 503);
  render(<App />);
  await findTitle("No song yet");

  const late = prepareLateAnswer();
  leaveAndReturnAt("2026-12-30T13:00:00Z");
  prepareAnswer(NO_PICKS, 503);
  leaveAndReturnAt("2026-12-30T14:00:00Z");
  await settle();
  late.reject(new TypeError("Failed to fetch"));
  await settle();

  expect(await findTitle("No song yet")).toBeVisible();
});

test("still updates after a clock that was ahead is corrected", async () => {
  setClock("2027-01-30T12:00:00Z");
  await openPage();

  prepareAnswer(NEXT_PICK);
  leaveAndReturnAt("2026-12-31T12:00:00Z");

  expect(await findTitle("Lithium")).toBeVisible();
});

test("ignores an old answer that arrives after a newer one", async () => {
  const late = prepareLateAnswer();
  render(<App />);
  await findTitle("Loading today’s song");

  prepareAnswer(NEXT_PICK);
  leaveAndReturnAt("2026-12-31T00:00:01Z");
  await findTitle("Lithium");
  late.resolve(new Response(JSON.stringify(PICK)));
  await settle();

  expect(await findTitle("Lithium")).toBeVisible();
});

test("tells screen readers about each change", async () => {
  prepareNoConnection();
  render(<App />);
  // Changes are only announced inside an element that was already there.
  const status = screen.getByRole("status");
  expect(status).toHaveTextContent("Loading today’s song");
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
    "Loading today’s song",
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

test("tells screen readers when the Daily Pick is an earlier one", async () => {
  await openPage();

  // Today's isn't ready, so the API gives the same one again.
  leaveAndReturnAt("2026-12-31T00:00:01Z");

  await waitFor(() =>
    expect(screen.getByRole("status")).toHaveTextContent(
      `${NOTE} Glory Box by Portishead`,
    ),
  );
});

test("shows and announces a retry that fails at once, and keeps focus", async () => {
  prepareNoConnection();
  render(<App />);
  await findTitle("We couldn’t load today’s song");
  const button = screen.getByRole("button", { name: "Try again" });
  button.focus();

  fireEvent.click(button);
  await settle();

  expect(await findTitle("Loading today’s song")).toBeVisible();
  expect(screen.getByRole("status")).toHaveTextContent("Loading today’s song");
  expect(button).toHaveFocus();

  expect(await findTitle("We couldn’t load today’s song")).toBeVisible();
  expect(button).toHaveFocus();
});

const RED = [255, 0, 0];
const BLUE = [0, 0, 255];
const SKY_BLUE = [0, 150, 255];
const DULL_GREEN = [100, 120, 100];
const GREY = [128, 128, 128];
const BLACK = [0, 0, 0];
// Looks black, but isn't quite. Unknown Pleasures has a background like this.
const TINTED_BLACK = [0, 16, 21];

// Has the cover give these colours, each with its share of the picture.
function prepareCover(shares) {
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({
    drawImage() {},
    getImageData(_x, _y, width, height) {
      const pixels = shares.flatMap(([colour, share]) =>
        Array(Math.round(width * height * share)).fill([...colour, 255]),
      );
      return { data: Uint8ClampedArray.from(pixels.flat()) };
    },
  });
}

function pageColour() {
  const { style } = document.documentElement;
  return {
    strength: Number(style.getPropertyValue("--strength")),
    hue: Number(style.getPropertyValue("--hue")),
  };
}

function expectHue(hue) {
  expect(pageColour().strength).toBe(1);
  expect(Math.abs(pageColour().hue - hue)).toBeLessThan(1);
}

async function openPageWithCover(shares) {
  prepareCover(shares);
  await openPage();
  expect(pageColour().strength).toBe(0);
  fireEvent.load(screen.getByRole("img"));
}

// The hues are the published OKLCH values for these colours.
test.each([
  ["one colour", [[BLUE, 1]], 264],
  ["a colour among greys", [[GREY, 0.8], [RED, 0.2]], 29],
  ["a small strong colour and a large dull one", [[DULL_GREEN, 0.8], [RED, 0.2]], 29],
  ["one large colour and one small", [[RED, 0.3], [BLUE, 0.7]], 264],
  ["a colour on near-black", [[TINTED_BLACK, 0.9], [RED, 0.1]], 29],
])("takes the hue of a cover with %s", async (_, shares, hue) => {
  await openPageWithCover(shares);

  expectHue(hue);
});

test("counts neighbouring hues together", async () => {
  await openPageWithCover([[RED, 0.4], [BLUE, 0.3], [SKY_BLUE, 0.3]]);

  // Between the two blues, at about 250 and 264, though red outweighs either.
  expect(pageColour().hue).toBeGreaterThan(250);
  expect(pageColour().hue).toBeLessThan(265);
});

test.each([
  ["black and white", [[BLACK, 0.5], [[255, 255, 255], 0.5]]],
  ["near-black", [[TINTED_BLACK, 0.95], [GREY, 0.05]]],
])("stays grey for a %s cover", async (_, shares) => {
  await openPageWithCover(shares);

  expect(pageColour().strength).toBe(0);
});

test("stays grey when there is no cover", async () => {
  prepareCover([[BLUE, 1]]);

  await openPage({ cover_url: null });

  expect(pageColour().strength).toBe(0);
});

test("stays grey when the cover fails to load", async () => {
  prepareCover([[BLUE, 1]]);
  await openPage();

  failCover();

  expect(pageColour().strength).toBe(0);
});

test("asks to read the cover's colours", async () => {
  await openPage();

  expect(screen.getByRole("img")).toHaveAttribute("crossorigin", "anonymous");
});

test("still shows a cover whose host won't share its colours", async () => {
  await openPage();

  // Browsers refuse such an image when the page asks to read it.
  fireEvent.error(screen.getByRole("img"));

  const cover = screen.getByRole("img", { name: "Cover of Dummy" });
  expect(cover).toHaveAttribute("src", PICK.cover_url);
  expect(cover).not.toHaveAttribute("crossorigin");
  // What a browser does if the page tries to read it anyway.
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({
    drawImage() {},
    getImageData() {
      throw new DOMException("The canvas has been tainted.", "SecurityError");
    },
  });
  fireEvent.load(cover);
  expect(screen.getByRole("img")).toBeVisible();
  expect(pageColour().strength).toBe(0);
});

test("shows the cover in a browser that can't draw it to read it", async () => {
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);
  await openPage();

  fireEvent.load(screen.getByRole("img"));

  expect(screen.getByRole("img")).toBeVisible();
  expect(pageColour().strength).toBe(0);
});

test("goes back to grey until a new Daily Pick's cover has loaded", async () => {
  await openPageWithCover([[BLUE, 1]]);
  expect(pageColour().strength).toBe(1);

  prepareAnswer(NEXT_PICK);
  leaveAndReturnAt("2026-12-31T00:00:01Z");
  await findTitle("Lithium");
  expect(pageColour().strength).toBe(0);

  prepareCover([[RED, 1]]);
  fireEvent.load(screen.getByRole("img"));
  expectHue(29);
});
