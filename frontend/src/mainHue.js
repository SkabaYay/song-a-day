// The cover is shrunk to this many pixels a side before its colours are counted.
const SIZE = 48;
// Hues are counted in groups of 15 degrees.
const GROUPS = 24;
// Darker pixels than this can carry a tint that nobody can see.
const NEAR_BLACK = 0.25;
// A cover with less colour than this, on average, counts as grey.
const LEAST_CHROMA = 0.012;

/**
 * Returns the hue, in OKLCH degrees, that more of a loaded image's colour is
 * close to than any other. Returns null if it is nearly grey or the browser won't let us read it.
 */
export function mainHue(image) {
  const pixels = readPixels(image);
  return pixels && strongestHue(pixels);
}

function readPixels(image) {
  try {
    const canvas = document.createElement("canvas");
    canvas.width = SIZE;
    canvas.height = SIZE;
    const context = canvas.getContext("2d", { willReadFrequently: true });
    context.drawImage(image, 0, 0, SIZE, SIZE);
    return context.getImageData(0, 0, SIZE, SIZE).data;
  } catch {
    // The host doesn't share the image's colours, or the browser can't draw it.
    return null;
  }
}

function strongestHue(pixels) {
  const groups = Array.from({ length: GROUPS }, () => ({ chroma: 0, a: 0, b: 0 }));
  for (let i = 0; i < pixels.length; i += 4) {
    const { lightness, a, b } = toOklab(pixels[i], pixels[i + 1], pixels[i + 2]);
    if (lightness >= NEAR_BLACK) {
      const group = groups[Math.floor((hueOf(a, b) / 360) * GROUPS) % GROUPS];
      group.chroma += Math.hypot(a, b);
      group.a += a;
      group.b += b;
    }
  }

  const averageChroma = sum(groups).chroma / (pixels.length / 4);
  if (averageChroma < LEAST_CHROMA) {
    return null;
  }
  // Count each group with its neighbours, so that no hue is split at an edge.
  const strongest = groups
    .map((group, i) =>
      sum([groups.at(i - 1), group, groups[(i + 1) % GROUPS]]),
    )
    .reduce((best, group) => (group.chroma > best.chroma ? group : best));
  return hueOf(strongest.a, strongest.b);
}

function sum(groups) {
  return groups.reduce((total, group) => ({
    chroma: total.chroma + group.chroma,
    a: total.a + group.a,
    b: total.b + group.b,
  }));
}

function hueOf(a, b) {
  return ((Math.atan2(b, a) * 180) / Math.PI + 360) % 360;
}

// The published conversion from sRGB: https://bottosson.github.io/posts/oklab/
function toOklab(...channels) {
  const [red, green, blue] = channels.map((channel) => {
    const value = channel / 255;
    return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
  });
  const l = Math.cbrt(0.4122214708 * red + 0.5363325363 * green + 0.0514459929 * blue);
  const m = Math.cbrt(0.2119034982 * red + 0.6806995451 * green + 0.1073969566 * blue);
  const s = Math.cbrt(0.0883024619 * red + 0.2817188376 * green + 0.6299787005 * blue);
  return {
    lightness: 0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
    a: 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
    b: 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s,
  };
}
