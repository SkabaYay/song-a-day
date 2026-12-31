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
        <p>Song a Day</p>
        {pick && (
          <time dateTime={pick.date}>{DATE_FORMAT.format(new Date(pick.date))}</time>
        )}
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
      <h1>{pick.title}</h1>
      <p>{pick.artist}</p>
      {pick.explicit && <p>Explicit</p>}
      <dl>
        {pick.album && <Fact label="Album" value={album} />}
        <Fact label="Genre" value={pick.genre} />
        <Fact label="Popularity" value={pick.popularity_label} />
      </dl>
    </>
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

function Credit() {
  return (
    <footer>
      Song data from <a href="https://musicbrainz.org/">MusicBrainz</a> and{" "}
      <a href="https://listenbrainz.org/">ListenBrainz</a>. Covers from the{" "}
      <a href="https://coverartarchive.org/">Cover Art Archive</a>.
    </footer>
  );
}
