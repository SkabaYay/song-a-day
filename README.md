# Song a Day

Webapp that provides a song recommendation daily.

## Local setup (Windows)

You need PostgreSQL 18 running locally and the password for its `postgres` user.

From the repo root, in a PowerShell window:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup-db.ps1
```

The script asks for the `postgres` password, which it never displays or saves. It creates a limited `songaday` login that owns two databases, `songaday` and `songaday_test`, and writes their URLs to `.env`. Git ignores that file; `.env.example` shows what it contains.

It is safe to run again. If `.env` already exists, the script asks before replacing it. Replacing it also gives the `songaday` login a new password; keeping it leaves the password alone.

If PostgreSQL is installed elsewhere or uses another port, add `-PgBin "D:\path\to\bin"` or `-Port 5433`.
