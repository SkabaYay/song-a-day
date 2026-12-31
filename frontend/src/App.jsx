import { useEffect, useState } from "react";

// A Daily Pick belongs to a UTC date, whatever the Visitor's own time zone.
const DATE_FORMAT = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "long",
  year: "numeric",
  timeZone: "UTC",
});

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

function startLoading() {
  return { message: LOADING, askedOn: utcToday() };
}

export default function App() {
  // What the page shows, and the UTC date when it asked for it.
  const [{ pick, message, askedOn }, setAnswer] = useState(startLoading);

  async function load() {
    const askedOn = utcToday();
    const answer = await askForToday();
    setAnswer((shown) => {
      const isOutOfDate = askedOn < shown.askedOn;
      const wouldLoseSong = shown.pick && !answer.pick;
      return isOutOfDate || wouldLoseSong ? shown : { ...answer, askedOn };
    });
  }

  function retry() {
    setAnswer(startLoading());
    load();
  }

  useEffect(() => {
    load();
  }, []);

  useEffect(() => {
    // Only on returning to the tab, so the Song never changes under a Visitor.
    function refreshAfterMidnight() {
      if (document.visibilityState === "visible" && utcToday() !== askedOn) {
        load();
      }
    }
    document.addEventListener("visibilitychange", refreshAfterMidnight);
    return () =>
      document.removeEventListener("visibilitychange", refreshAfterMidnight);
  }, [askedOn]);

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
        {pick ? `${pick.title} by ${pick.artist}` : message.title}
      </p>
      <main>
        {pick ? (
          <DailyPick pick={pick} isEarlier={pick.date < askedOn} />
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
      {/* The key gives a new cover a fresh start if the last one failed. */}
      <Cover key={pick.cover_url} address={pick.cover_url} album={pick.album} />
      <div className="details">
        {isEarlier && (
          <p className="note">
            Today’s song isn’t ready yet. Here’s the latest one.
          </p>
        )}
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
  const [failed, setFailed] = useState(false);
  if (!address || failed) {
    return <Placeholder />;
  }
  return (
    <img
      className="cover"
      src={address}
      alt={album ? `Cover of ${album}` : "Album cover"}
      onError={() => setFailed(true)}
    />
  );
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
            <a href={address}>{name}</a>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Credit() {
  return (
    <footer>
      Song data from <a href="https://musicbrainz.org/">MusicBrainz</a> and{" "}
      <a href="https://listenbrainz.org/">ListenBrainz</a>. Covers from the{" "}
      <a href="https://coverartarchive.org/">Cover Art Archive</a>.
    </footer>
  );
}
