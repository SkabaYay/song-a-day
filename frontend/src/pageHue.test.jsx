import { fireEvent, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";

import {
  NEXT_PICK,
  PICK,
  failCover,
  findTitle,
  leaveAndReturnAt,
  openPage,
  prepareAnswer,
} from "./testHelpers.jsx";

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

function browserColour() {
  return document.querySelector('meta[name="theme-color"]').content;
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

test("gives the browser's own bars the page's background", async () => {
  await openPageWithCover([[BLUE, 1]]);

  // The lightness and chroma of --background in App.css.
  expect(browserColour()).toMatch(/^oklch\(0\.23 0\.028 26[34]\.\d+\)$/);

  prepareAnswer(NEXT_PICK);
  leaveAndReturnAt("2026-12-31T00:00:01Z");
  await findTitle("Lithium");
  expect(browserColour()).toBe("#1d1d1d");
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
