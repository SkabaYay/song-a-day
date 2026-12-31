# Development setup

## Databases (Windows)

You need PostgreSQL 18 running locally and the password for its `postgres` user.

From the repo root, in a PowerShell window:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup-db.ps1
```

The script asks for the `postgres` password, which it never displays or saves. It creates a limited `songaday` login that owns two databases, `songaday` and `songaday_test`, and writes their URLs to `.env`. Git ignores that file; `.env.example` shows what it contains.

`.env` can also hold an optional ListenBrainz token and a setting that turns Clips off, which `.env.example` explains.

It is safe to run again. If `.env` already exists, the script asks before replacing it. Replacing it discards everything in it, including any optional settings, and gives the `songaday` login a new password; keeping it leaves the password alone.

If PostgreSQL is installed elsewhere or uses another port, add `-PgBin "D:\path\to\bin"` or `-Port 5433`.

## Backend

You need Python 3.12. From the repo root, in PowerShell, install the packages:

```powershell
cd backend
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
```

Then, still in `backend`:

```powershell
.venv\Scripts\python -m flask --app songaday db upgrade  # create or update the tables
.venv\Scripts\python -m pytest                          # run the tests
.venv\Scripts\python -m flask --app songaday run        # start the app
```

While it runs, <http://localhost:5000> shows the page, once you have built it as described under [Frontend](#frontend). Until then it shows how to build it. <http://localhost:5000/api/today> works either way. It returns today's Daily Pick as JSON, or the latest earlier one if today has none. Until a pick has been chosen, it returns a 503 error.

To choose songs for today and the next 3 days, in UTC:

```powershell
.venv\Scripts\python -m flask --app songaday pick-daily
```

It searches ListenBrainz, so it needs an internet connection and takes several seconds or more per date. It prints each new pick and leaves dates that already have one alone, so it is safe to run again. Add `--days 30` to fill 30 days, counting today. If a date can't be filled, it stops there with an error and keeps the dates before it.

To replace the pick for today or a later date:

```powershell
.venv\Scripts\python -m flask --app songaday replace-pick 2027-01-15
```

It prints the old and new picks. The old song is never picked again. If no replacement is found, the old pick stays.

Run `db upgrade` again whenever a new migration is added. It updates the database in `DATABASE_URL`.

The tests use only the database in `TEST_DATABASE_URL`, which they empty and rebuild with the same migrations on every run. They refuse to start if it is missing or if the database's name doesn't end in `_test`.

## Frontend

You need Node.js 22 (22.22.2 or later), 24 (24.15 or later), or 26 or later. From the repo root, in PowerShell, install the packages:

```powershell
cd frontend
npm ci
```

If PowerShell says that running scripts is disabled, use `npm.cmd` instead of `npm`.

Then, still in `frontend`:

```powershell
npm test         # run the tests
npm run build    # build the page for Flask to serve
npm run dev      # start a server that shows edits at once
```

Flask serves the page from `frontend/dist`, which Git ignores. Run `npm run build` again to see your changes there, then reload the page. Flask doesn't need restarting.

`npm run dev` shows the page at <http://localhost:5173>, with no build needed. It passes requests for `/api` to Flask on port 5000, so start the backend too, in another window.

The tests need neither Flask nor a database. The backend's tests don't need Node.js.
