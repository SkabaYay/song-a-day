# Development setup

## Databases (Windows)

You need PostgreSQL 18 running locally and the password for its `postgres` user.

From the repo root, in a PowerShell window:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup-db.ps1
```

The script asks for the `postgres` password, which it never displays or saves. It creates a limited `songaday` login that owns two databases, `songaday` and `songaday_test`, and writes their URLs to `.env`. Git ignores that file; `.env.example` shows what it contains.

`.env` can also hold an optional ListenBrainz token, which `.env.example` explains.

It is safe to run again. If `.env` already exists, the script asks before replacing it. Replacing it discards everything in it, including any ListenBrainz token, and gives the `songaday` login a new password; keeping it leaves the password alone.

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

The app has no pages yet, so every address returns "Not Found".

Run `db upgrade` again whenever a new migration is added. It updates the database in `DATABASE_URL`.

The tests use only the database in `TEST_DATABASE_URL`, which they empty and rebuild with the same migrations on every run. They refuse to start if it is missing or if the database's name doesn't end in `_test`.
