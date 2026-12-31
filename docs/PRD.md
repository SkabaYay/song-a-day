# PRD: Song a Day (MVP)

**Date:** 2026-12-20 · **Status:** Approved

## 1. Context

A public website that shows everyone the same song each day, with its genre and popularity. After the MVP, accounts and star ratings turn it into a shared conversation about that day's song.

## 2. Goals and non-goals

**Goals**
- A visitor opens the site and immediately sees today's song, its genre and its popularity.
- Each day brings a surprise mix of genre and popularity.
- The daily pick runs without manual work.
- Accounts and ratings can be added without restructuring the data.

**Not in the MVP:** accounts, ratings, comments, archive page, visitor-chosen filters, full-track playback, admin web page, ads.

**It fails if** the page is ever blank, songs repeat, or labels are plainly wrong (an unknown track called "Popular").

## 3. Users

- **Visitor (the public):** wants a quick daily discovery, then goes to their preferred streaming platform for the full song. No sign-in.
- **Owner:** needs to see that the daily pick worked and to replace a bad one.

## 4. Key decisions

- One shared song a day; genre and popularity both vary and are displayed.
- Popularity labels: "Popular", "Moderate", "Niche".
- Artists can repeat; songs can't.
- The page displays the song, plays a short clip if possible, and links out for the full track.
- React (JavaScript) frontend, Flask (Python) backend, Postgres database.
- Free at launch, might make money later.

## 5. Requirements

### Daily pick
- **R1** Exactly one song per UTC date, the same for every visitor.
- **R2** Genre comes from a large curated list (101 to start), easy to extend. Each has an equal chance, but can't be used if it appears on any of the 7 days before or after the date. Popularity label is chosen at random. A few genre and label pairs that give wrong results are blocked.
- **R3** A song is never reused. The same title by the same artist counts as the same song, even as a different recording. Artists may repeat at any time.
- **R4** Today and the next 3 days are kept filled. Running the job again adds nothing extra. Missed past dates are not filled in later.
- **R5** If no song qualifies or the music service fails, try another genre/label, up to 10 times per date, then stop with an error the scheduler reports. Dates already filled are kept.
- **R6** The owner can replace the pick for today or a later date with one command. The new pick gets a fresh genre and label. If none is found, the old pick stays.

### Page
- **R7** Show date, cover, title, artist, album, year, genre and popularity label. The year is the album release's, so show it beside the album. Don't show the listener count: it is not a worldwide figure.
- **R8** Link to Apple Music (matched song), and Spotify and YouTube (search links, no API needed). If there is no Apple match, use an Apple search link.
- **R9** If a clip exists, a button on the cover plays and pauses it. No autoplay, because browsers generally block sound before interaction. No clip means no button; everything else works.
- **R10** Missing cover shows a designed placeholder. Explicit songs are labelled when known.
- **R11** Usable on phones, by keyboard and with screen readers.
- **R12** Show MusicBrainz/ListenBrainz credit always, and "provided courtesy of iTunes" plus an approved Apple store badge whenever a clip is shown.

### Reliability
- **R13** Visitors' page loads never trigger our server to call a music service.
- **R14** If today's pick is missing, show the latest earlier pick with its real date. With no picks at all, show a friendly message.
- **R15** Future picks are never exposed by the API.
- **R16** A `CLIPS_ENABLED` setting turns off clips and the iTunes credit without a code change.

## 6. Architecture

```
Scheduler (daily) -> flask pick-daily -> ListenBrainz (song, genre, listeners)
                            |         -> iTunes Search (clip, Apple link)
                            v
                        Postgres <- Flask GET /api/today <- React page
```

- **Backend:** Flask, SQLAlchemy, Flask-Migrate, psycopg 3, `requests`, pytest.
- **Frontend:** React with Vite, plain JavaScript and CSS, Vitest. Flask serves the built files, so there is one site to deploy.
- **Database:** Postgres for local, test and production. Connections come from `DATABASE_URL` / `TEST_DATABASE_URL` in an uncommitted `.env`. Tests refuse any database whose name doesn't end in `_test`.
- **Boundaries:** selection rules contain no network code. Each music source sits in its own module so it can be replaced.
- **Commands:** `flask pick-daily` (optional `--days N`, counting today, default 4), `flask replace-pick DATE`.

**Data**
- `songs`: `recording_mbid` (unique), matching key (unique, from the normalised title and artist, enforces R3), title, artist, album, year, cover release ID, Apple URL, clip URL, explicit flag.
- `daily_picks`: `date` (unique), `song_id` (unique), genre, popularity label, listener count.
- Later: `users`, and `ratings` (user + daily pick unique, 1-5 stars).

**API:** `GET /api/today` returns today's pick, or the latest earlier one, as one flat JSON object. Unknown details are `null`, as is the clip when `CLIPS_ENABLED=false`. It returns 503 when there are none, and is never cached. The page builds the search links itself.

**Approaches considered:** Django (login and admin built in), Next.js (one language, leaves Python unused), static site plus script (cheapest, but ratings mean a rebuild). React + Flask was chosen for familiarity; login and admin tools must be added by hand later.

## 7. Music sources

Findings below come from testing the APIs on 2026-12-20.

### ListenBrainz (`https://api.listenbrainz.org`)
No token was needed in testing. Docs and a MetaBrainz post suggest some endpoints now require one, so support an optional token. Limit observed: 30 requests per window of roughly 10 seconds; obey the `X-RateLimit-*` headers. Make at most one call per second, and identify the site on every request with the User-Agent `SongADay/0.1 ( https://github.com/SkabaYay/song-a-day )`, or ListenBrainz may block it.

1. `GET /1/lb-radio/tags?tag=jazz&operator=OR&pop_begin=0&pop_end=10&count=N` returns a list of `{recording_mbid, percent, source, tag_count}`. Keep only `source: "recording"`, meaning the song itself has the tag. `artist` and `release-group` (album) matches are often wrong: in tests on 2026-12-26, album matches listed Coldplay and Adele as jazz, and Daft Punk as classical.
2. `POST /1/popularity/recording` with `{"recording_mbids": [...]}` returns `total_listen_count` and `total_user_count`. Either can be null; reject nulls.
3. `POST /1/metadata/recording/` with `{"recording_mbids": [...], "inc": "artist release"}` returns, keyed by ID: `recording.name`, `recording.length` (ms), `artist.name`, `release.name`, `release.year`, `release.caa_release_mbid`. Recordings with no metadata are left out. The `GET` version would need a very long URL for hundreds of IDs.

**The popularity scale is inverted.** `percent` near 0 is the MOST popular and near 100 the least, although the docs imply the reverse. Jazz at 0-20 returned songs with about 9,000-89,000 listeners; at 80-100, under 250 or null. The ranges only narrow the search: many candidates fall outside the drawn label's listener range and are discarded. Always check the label against `total_user_count`.

| Label | Query range | `total_user_count` |
|---|---|---|
| Popular | 0-10 | 40,000+ |
| Moderate | 10-50 | 5,000-39,999 |
| Niche | 50-90 | 300-4,999 |

These are starting values from a small sample. Keep them as constants and tune them.

### Covers
`https://coverartarchive.org/release/{caa_release_mbid}/front-500` (also 250 and 1200). May return 404.

### iTunes Search (clips)
`GET https://itunes.apple.com/search?term=ARTIST+TITLE&entity=song` needed no key. Results include `trackName`, `artistName`, `trackViewUrl`, `previewUrl`. Documented limit: about 20 calls a minute. Accept a match only if title and artist agree and length is within 5 seconds; confirm the duration and explicit field names during the build.

## 8. Licensing and risks

| Risk | Handling |
|---|---|
| Genre data is non-commercial (CC BY-NC-SA) | Before any income, get a MetaBrainz commercial licence (listed from $100/month) or replace the source |
| MetaBrainz asks pre-revenue start-ups expecting income to register | Owner contacts them before launch |
| Apple clips must promote the song, be streamed and never stored, and not be for "entertainment" | Plausible but not certain to qualify. Use `CLIPS_ENABLED`; turn clips off before adding ads unless Apple agrees |
| Cover image usage terms not confirmed | Check before launch |
| ListenBrainz outage or change | 3-day buffer, fallback to the last pick, replaceable source module |

Ruled out: Last.fm and Deezer (non-commercial terms) and Spotify's API (restricted developer access).

## 9. Acceptance checks

- On an empty database, `pick-daily` creates 4 picks; a second run adds none.
- 30 picks generated locally with `pick-daily --days 30`, read by the owner: no repeated songs, believable labels, sensible genres.
- With music services blocked, the page still loads. With today's pick deleted, the previous one appears under its own date.
- The API never returns a future pick.
- With `CLIPS_ENABLED=false`, the clip button and iTunes credit disappear.
- Page checked at phone and desktop widths and by keyboard; all three links work.
- Automated tests pass without live network calls.

## 10. Suggested build order

1. Local setup, Flask skeleton, data models
2. ListenBrainz client
3. Picker rules and commands
4. `/api/today`
5. React page
6. Clips (last, as they are optional)
7. Deployment: web service, Postgres, daily job at an odd minute. Compare host prices with the owner before creating accounts.

**Dev environment (Windows 11):** Python 3.12 installed. PostgreSQL 18.6 running on port 5432, tools in `C:\Program Files\PostgreSQL\18\bin`, not on PATH. Node.js 26 installed. The folder is not yet a git repository.

## 11. Defaults and open questions

Current defaults, open to change: UTC midnight rollover, listener thresholds, hiding the listener count, allowing explicit songs with a label, 7-day genre gap, 3-day buffer.

**Still open:** visual design, hosting provider, and domain name. None blocks the build; the visual design gets settled along the way.
