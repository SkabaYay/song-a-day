import { readFileSync } from "node:fs";
import { join } from "node:path";

import { expect, test } from "vitest";

const css = readFileSync(join(import.meta.dirname, "App.css"), "utf8");

// Each colour in the stylesheet, as its fixed lightness and chroma.
const COLOURS = Object.fromEntries(
  [...css.matchAll(/--(\w+): oklch\(([\d.]+) calc\(([\d.]+) \*/g)].map(
    ([, name, lightness, chroma]) => [name, [Number(lightness), Number(chroma)]],
  ),
);

// Every pairing of text and background that the page could use.
const PAIRS = [
  ...["text", "quiet", "link"].flatMap((text) =>
    ["background", "button", "highlight"].map((behind) => [text, behind]),
  ),
  // Try again has dark text on a light button, which lightens under a pointer.
  ["button", "link"],
  ["button", "text"],
];

// The relative luminance that WCAG defines, by way of the published OKLab matrices.
function luminance([lightness, chroma], strength, hue) {
  const angle = (hue * Math.PI) / 180;
  const a = chroma * strength * Math.cos(angle);
  const b = chroma * strength * Math.sin(angle);
  const l = (lightness + 0.3963377774 * a + 0.2158037573 * b) ** 3;
  const m = (lightness - 0.1055613458 * a - 0.0638541728 * b) ** 3;
  const s = (lightness - 0.0894841775 * a - 1.291485548 * b) ** 3;
  const [red, green, blue] = [
    4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
    -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
    -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s,
  ].map((channel) => Math.min(1, Math.max(0, channel)));
  return 0.2126 * red + 0.7152 * green + 0.0722 * blue;
}

function contrast(one, other, strength, hue) {
  const [dark, light] = [one, other]
    .map((name) => luminance(COLOURS[name], strength, hue))
    .sort((x, y) => x - y);
  return (light + 0.05) / (dark + 0.05);
}

test("measures contrast as WCAG does", () => {
  COLOURS.white = [1, 0];
  COLOURS.black = [0, 0];

  expect(contrast("white", "black", 1, 0)).toBeCloseTo(21, 1);
});

test.each(PAIRS)("%s is readable on %s for every hue, and in grey", (text, behind) => {
  let lowest = contrast(text, behind, 0, 0);
  for (let hue = 0; hue < 360; hue += 1) {
    lowest = Math.min(lowest, contrast(text, behind, 1, hue));
  }

  // The least that WCAG AA allows for text of this size.
  expect(lowest).toBeGreaterThanOrEqual(4.5);
});

test("only fades for Visitors who haven't asked for less motion", () => {
  const allowed = css.match(
    /@media \(prefers-reduced-motion: no-preference\) \{([\s\S]*?)\n\}/,
  )[1];

  expect(allowed).toMatch(/transition:[^;]*0\.6s/);
  expect(css.replace(allowed, "")).not.toMatch(/transition|animation/);
});
