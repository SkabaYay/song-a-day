import { useEffect, useState } from "react";

// A Daily Pick belongs to a UTC date, whatever the Visitor's own time zone.
const DATE_FORMAT = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "long",
  year: "numeric",
  timeZone: "UTC",
});

export default function App() {
  const [pick, setPick] = useState(null);

  useEffect(() => {
    async function load() {
      const response = await fetch("/api/today");
      if (response.ok) {
        setPick(await response.json());
      }
    }
    load();
  }, []);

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
      <main>{pick && <DailyPick pick={pick} />}</main>
      <Credit />
    </>
  );
}

function DailyPick({ pick }) {
  // The year belongs to the album's release, so it means nothing alone.
  const album = pick.year ? `${pick.album} (${pick.year})` : pick.album;
  return (
    <>
      {/* The key gives a new cover a fresh start if the last one failed. */}
      <Cover key={pick.cover_url} address={pick.cover_url} album={pick.album} />
      <div className="details">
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
