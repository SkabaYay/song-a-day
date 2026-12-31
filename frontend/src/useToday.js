import { useEffect, useRef, useState } from "react";

const NOT_READY = "Today’s song isn’t ready yet. Here’s the latest one.";
const COULD_NOT_CHECK =
  "We couldn’t check for today’s song. Here’s the last one we have.";
const LOADING = { title: "Loading today’s song…" };
const NO_PICKS = {
  title: "No song yet",
  text: "The first one is on its way, so check back soon.",
};
const FAILED = {
  title: "We couldn’t load today’s song",
  text: "Please try again.",
  canRetry: true,
};

// A retry can fail at once, so it shows as loading for at least this long, in
// milliseconds. Otherwise nothing would seem to happen.
const RETRY_DELAY = 500;

// Like the API's dates, "2026-12-30". These sort in date order as text.
function utcToday() {
  return new Date().toISOString().slice(0, 10);
}

// Returns either the Daily Pick or the message to show without one.
async function askForToday() {
  try {
    const response = await fetch("/api/today");
    if (response.status === 503) {
      return { message: NO_PICKS };
    }
    if (response.ok) {
      return { pick: await response.json() };
    }
  } catch {
    // There was no connection, or the answer couldn't be read.
  }
  return { message: FAILED };
}

// Decides what to show once an answer has come. A Daily Pick always beats a
// message. Otherwise the newer request wins.
function choose(shown, answer) {
  const isLate = answer.request < shown.request;
  if (!shown.pick) {
    return isLate && !answer.pick ? shown : answer;
  }
  if (isLate) {
    return shown;
  }
  if (answer.pick) {
    return answer;
  }
  // Keep the Song, but remember what this answer says about today's.
  return answer.message === NO_PICKS
    ? { ...shown, askedOn: answer.askedOn, failedOn: null }
    : { ...shown, failedOn: answer.askedOn };
}

// Explains a Daily Pick that isn't today's.
function noteFor({ pick, askedOn, failedOn }) {
  // A failure says nothing about whether today's is ready. It only matters if
  // the date has changed since the API last answered.
  const date = failedOn ?? askedOn;
  if (!pick || pick.date >= date) {
    return null;
  }
  return date === askedOn ? NOT_READY : COULD_NOT_CHECK;
}

/**
 * Keeps today's Daily Pick up to date. Returns the `pick` with any `note` about
 * it, or the `message` to show without one, and `retry` to ask again.
 */
export function useToday() {
  // What the page shows, with the number of the request that it came from and
  // the UTC date when that was made. `failedOn` is the date of a later request
  // that failed, if any.
  const [shown, setShown] = useState(() => ({
    message: LOADING,
    askedOn: utcToday(),
    request: 0,
  }));
  const requests = useRef(0);

  async function load() {
    const request = ++requests.current;
    const askedOn = utcToday();
    const answer = { ...(await askForToday()), askedOn, request };
    setShown((shown) => choose(shown, answer));
  }

  function retry() {
    // Keep the button, so that a Visitor using a keyboard keeps their place.
    setShown((shown) => ({ ...shown, message: { ...LOADING, canRetry: true } }));
    setTimeout(load, RETRY_DELAY);
  }

  useEffect(() => {
    load();
  }, []);

  const { pick, message, askedOn } = shown;
  const note = noteFor(shown);
  const isWaitingForToday = note !== null || message === NO_PICKS;

  useEffect(() => {
    // Ask only on returning to the tab, never while a Visitor is looking at it.
    function refreshOnReturn() {
      const mayHaveChanged = isWaitingForToday || utcToday() !== askedOn;
      if (document.visibilityState === "visible" && mayHaveChanged) {
        load();
      }
    }
    document.addEventListener("visibilitychange", refreshOnReturn);
    return () => document.removeEventListener("visibilitychange", refreshOnReturn);
  }, [askedOn, isWaitingForToday]);

  return { pick, note, message, retry };
}
