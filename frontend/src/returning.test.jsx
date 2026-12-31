import { act, render, screen, waitFor } from "@testing-library/react";
import { expect, test, vi } from "vitest";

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
  prepareLateAnswer,
  prepareNoAnswer,
  prepareNoConnection,
  setClock,
  setTabVisibility,
  settle,
} from "./testHelpers.jsx";

const COULD_NOT_CHECK = "We couldn’t check for today’s song. Here’s the last one we have.";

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
  ...FAILURES,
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

test.each([
  ["the API fails", () => prepareAnswer("Internal Server Error", 500), COULD_NOT_CHECK],
  ["there is no connection", prepareNoConnection, COULD_NOT_CHECK],
  ["the API has no Daily Pick", () => prepareAnswer(NO_PICKS, 503), NOTE],
])("explains and announces an old Song kept when %s", async (_, prepareFailure, note) => {
  await openPage();

  prepareFailure();
  leaveAndReturnAt("2026-12-31T08:00:00Z");

  expect(await screen.findByText(note)).toBeVisible();
  expect(screen.getByRole("status")).toHaveTextContent(`${note} Glory Box by Portishead`);

  prepareAnswer(NEXT_PICK);
  leaveAndReturnAt("2026-12-31T09:00:00Z");
  await findTitle("Lithium");
  expect(screen.queryByText(note)).not.toBeInTheDocument();
});

test("keeps saying that today's isn't ready when a later check fails", async () => {
  await openPage({ date: "2026-12-29" });

  prepareNoConnection();
  leaveAndReturnAt("2026-12-30T13:00:00Z");
  await settle();

  expect(screen.getByText(NOTE)).toBeVisible();
});

test("adds no note when a check fails but the Song is still today's", async () => {
  setClock("2026-12-31T12:00:00Z");
  await openPage({ date: "2026-12-30" });
  prepareNoConnection();

  // The clock was a day ahead, and has been corrected.
  leaveAndReturnAt("2026-12-30T12:00:00Z");

  await waitFor(() =>
    expect(screen.getByRole("status").textContent).toBe("Glory Box by Portishead"),
  );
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
  await findTitle("Loading today’s song…");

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
  await findTitle("Loading today’s song…");

  prepareAnswer(NEXT_PICK);
  leaveAndReturnAt("2026-12-31T00:00:01Z");
  await findTitle("Lithium");
  late.resolve(new Response(JSON.stringify(PICK)));
  await settle();

  expect(await findTitle("Lithium")).toBeVisible();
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
