import { useEffect, useRef, useState } from "react";

import { mainHue } from "./mainHue.js";

// A Daily Pick belongs to a UTC date, whatever the Visitor's own time zone.
const DATE_FORMAT = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "long",
  year: "numeric",
  timeZone: "UTC",
});

const EARLIER_NOTE = "Today’s song isn’t ready yet. Here’s the latest one.";
const LOADING = { title: "Loading today’s song" };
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

export default function App() {
  // What the page shows, with the number of the request that it came from and
  // the UTC date when that was made.
  const [{ pick, message, askedOn }, setShown] = useState(() => ({
    message: LOADING,
    askedOn: utcToday(),
    request: 0,
  }));
  const requests = useRef(0);

  async function load() {
    const request = ++requests.current;
    const date = utcToday();
    const answer = await askForToday();
    setShown((shown) => {
      const isLate = request < shown.request;
      // A Daily Pick always beats a message. Otherwise the newer request wins.
      const isWorse = answer.pick
        ? shown.pick && isLate
        : shown.pick || isLate;
      return isWorse ? shown : { ...answer, askedOn: date, request };
    });
  }

  function retry() {
    // Keep the button, so that a Visitor using a keyboard keeps their place.
    setShown((shown) => ({ ...shown, message: { ...LOADING, canRetry: true } }));
    setTimeout(load, RETRY_DELAY);
  }

  useEffect(() => {
    load();
  }, []);

  const isEarlier = pick && pick.date < askedOn;
  const isWaitingForToday = isEarlier || message === NO_PICKS;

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

  return (
    <>
      <header>
        <div className="bar">
          <p>Song a Day</p>
          {pick && (
            <time dateTime={pick.date}>{DATE_FORMAT.format(new Date(pick.date))}</time>
          )}
        </div>
      </header>
      {/* Screen readers announce changes to this, so it must always be here. */}
      <p role="status" className="visually-hidden">
        {isEarlier && `${EARLIER_NOTE} `}
        {pick
          ? `${pick.title} by ${pick.artist}`
          : [message.title, message.text].filter(Boolean).join(". ")}
      </p>
      <main>
        {pick ? (
          <DailyPick pick={pick} isEarlier={isEarlier} />
        ) : (
          <Message {...message} onRetry={retry} />
        )}
      </main>
      <Credit />
    </>
  );
}

function Message({ title, text, canRetry, onRetry }) {
  return (
    <>
      <Placeholder />
      <div className="details">
        <h1>{title}</h1>
        {text && <p>{text}</p>}
        {canRetry && (
          <button type="button" onClick={onRetry}>
            Try again
          </button>
        )}
      </div>
    </>
  );
}

function DailyPick({ pick, isEarlier }) {
  // The year belongs to the album's release, so it means nothing alone.
  const album = pick.year ? `${pick.album} (${pick.year})` : pick.album;
  return (
    <>
      {/* The key gives each new cover a fresh start. */}
      <Cover key={pick.cover_url} address={pick.cover_url} album={pick.album} />
      <div className="details">
        {isEarlier && <p className="note">{EARLIER_NOTE}</p>}
        <div>
          <h1>{pick.title}</h1>
          <p className="artist">
            {pick.artist} {pick.explicit && <span className="explicit">Explicit</span>}
          </p>
        </div>
        <dl>
          {pick.album && <Fact label="Album" value={album} />}
          <Fact label="Genre" value={pick.genre} />
          <Fact label="Popularity" value={pick.popularity_label} />
        </dl>
        <ListeningLinks pick={pick} />
      </div>
    </>
  );
}

function Cover({ address, album }) {
  const [failures, setFailures] = useState(0);
  const [hue, setHue] = useState(null);
  usePageHue(hue);
  // Asking to read the colours makes the image fail if its host refuses, so a
  // second attempt only shows it.
  const readsColours = failures === 0;
  if (!address || failures > 1) {
    return <Placeholder />;
  }
  return (
    <img
      key={failures}
      className="cover"
      src={address}
      crossOrigin={readsColours ? "anonymous" : undefined}
      alt={album ? `Cover of ${album}` : "Album cover"}
      onLoad={(event) => setHue(mainHue(event.currentTarget))}
      onError={() => setFailures(failures + 1)}
    />
  );
}

// Gives the whole page a hue, or leaves it grey if that is null.
function usePageHue(hue) {
  useEffect(() => {
    if (hue === null) {
      return undefined;
    }
    const { style } = document.documentElement;
    style.setProperty("--hue", hue);
    style.setProperty("--strength", 1);
    return () => style.setProperty("--strength", 0);
  }, [hue]);
}

// Rings like a record's grooves.
function Placeholder() {
  return (
    <div className="cover placeholder" data-testid="placeholder" aria-hidden="true">
      <svg viewBox="0 0 100 100">
        {[48, 38, 29, 17, 2.5].map((radius) => (
          <circle key={radius} cx="50" cy="50" r={radius} />
        ))}
      </svg>
    </div>
  );
}

function Fact({ label, value }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}

function ListeningLinks({ pick }) {
  const search = encodeURIComponent(`${pick.artist} ${pick.title}`);
  const links = {
    Spotify: `https://open.spotify.com/search/${search}`,
    YouTube: `https://www.youtube.com/results?search_query=${search}`,
    // Apple sends an address without a country to the right country's store.
    "Apple Music":
      pick.apple_url ?? `https://music.apple.com/search?term=${search}`,
  };
  return (
    <section className="listen" aria-labelledby="listen">
      <h2 id="listen">Listen to the full song</h2>
      {/* The role keeps this a list in Safari, which drops unstyled ones. */}
      <ul role="list">
        {Object.entries(links).map(([name, address]) => (
          <li key={name}>
            <NewTabLink address={address}>{name}</NewTabLink>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Credit() {
  return (
    <footer>
      Song data from{" "}
      <NewTabLink address="https://musicbrainz.org/">MusicBrainz</NewTabLink> and{" "}
      <NewTabLink address="https://listenbrainz.org/">ListenBrainz</NewTabLink>. Covers
      from the{" "}
      <NewTabLink address="https://coverartarchive.org/">Cover Art Archive</NewTabLink>.
    </footer>
  );
}

function NewTabLink({ address, children }) {
  return (
    <a href={address} target="_blank" rel="noopener">
      {children}
      <span className="visually-hidden"> (opens in a new tab)</span>
    </a>
  );
}
