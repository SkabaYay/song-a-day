import { useEffect, useState } from "react";

import { mainHue } from "./mainHue.js";
import { useToday } from "./useToday.js";

// A Daily Pick belongs to a UTC date, whatever the Visitor's own time zone.
const DATE_FORMAT = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "long",
  year: "numeric",
  timeZone: "UTC",
});

export default function App() {
  const { pick, note, message, retry } = useToday();

  return (
    <>
      <header>
        <div className="bar">
          <p translate="no">Song a Day</p>
          {pick && (
            <time dateTime={pick.date}>{DATE_FORMAT.format(new Date(pick.date))}</time>
          )}
        </div>
      </header>
      {/* Screen readers announce changes to this, so it must always be here. */}
      <p role="status" className="visually-hidden">
        {note && `${note} `}
        {pick ? (
          <>
            <span translate="no">{pick.title}</span> by{" "}
            <span translate="no">{pick.artist}</span>
          </>
        ) : (
          [message.title, message.text].filter(Boolean).join(". ")
        )}
      </p>
      <main>
        {pick ? (
          <DailyPick pick={pick} note={note} />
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

function DailyPick({ pick, note }) {
  // The year belongs to the album's release, so it means nothing alone.
  const album = pick.year ? `${pick.album} (${pick.year})` : pick.album;
  return (
    <>
      {/* The key gives each new cover a fresh start. */}
      <Cover key={pick.cover_url} address={pick.cover_url} album={pick.album} />
      <div className="details">
        {note && <p className="note">{note}</p>}
        <div>
          <h1 translate="no">{pick.title}</h1>
          <p className="artist">
            <span translate="no">{pick.artist}</span>{" "}
            {pick.explicit && <span className="explicit">Explicit</span>}
          </p>
        </div>
        <dl>
          {pick.album && <Fact label="Album" value={album} translate="no" />}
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
      fetchPriority="high"
      alt={album ? `Cover of ${album}` : "Album cover"}
      onLoad={(event) => setHue(mainHue(event.currentTarget))}
      onError={() => setFailures(failures + 1)}
    />
  );
}

// The --background in App.css, repeated because a meta tag can't use CSS variables.
const GREY_BACKGROUND = "#1d1d1d";
const tintedBackground = (hue) => `oklch(0.23 0.028 ${hue})`;

// Gives the whole page a hue, or leaves it grey if that is null.
function usePageHue(hue) {
  useEffect(() => {
    if (hue === null) {
      return undefined;
    }
    const { style } = document.documentElement;
    style.setProperty("--hue", hue);
    style.setProperty("--strength", 1);
    // Some browsers colour their own bars with this.
    const themeColour = document.querySelector('meta[name="theme-color"]');
    themeColour.content = tintedBackground(hue);
    return () => {
      style.setProperty("--strength", 0);
      themeColour.content = GREY_BACKGROUND;
    };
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

function Fact({ label, value, translate }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd translate={translate}>{value}</dd>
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

// The text of each of these links is a name, so it is never translated.
function NewTabLink({ address, children }) {
  return (
    <a href={address} target="_blank" rel="noopener">
      <span translate="no">{children}</span>
      <span className="visually-hidden"> (opens in a new tab)</span>
    </a>
  );
}
