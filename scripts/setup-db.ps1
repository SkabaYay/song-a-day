<#
.SYNOPSIS
Creates the local Song a Day databases and writes their URLs to .env.

.DESCRIPTION
Safe to run again: it never deletes a database or changes any other one,
and it asks before replacing an existing .env.
#>
param(
    [string]$PgBin = 'C:\Program Files\PostgreSQL\18\bin',
    [int]$Port = 5432
)

$ErrorActionPreference = 'Stop'

$login = 'songaday'
$databases = [ordered]@{
    DATABASE_URL      = 'songaday'
    TEST_DATABASE_URL = 'songaday_test'
}
$envFile = Join-Path (Split-Path $PSScriptRoot -Parent) '.env'
$psql = Join-Path $PgBin 'psql.exe'

# SQL goes through stdin and passwords through PGPASSWORD, so that neither
# appears in the process list.
function Invoke-Sql($Sql, $User, $Password, $Database, $HostName = 'localhost', $HostPort = $Port) {
    $previous = $env:PGPASSWORD
    $env:PGPASSWORD = $Password
    try {
        $Sql | & $psql -X -w -q -A -t -v ON_ERROR_STOP=1 -h $HostName -p $HostPort -U $User -d $Database
        if ($LASTEXITCODE -ne 0) {
            throw "Postgres refused a request as '$User' on database '$Database'. See the message above."
        }
    }
    finally {
        $env:PGPASSWORD = $previous
    }
}

function Invoke-AdminSql($Sql) {
    Invoke-Sql $Sql -User 'postgres' -Password $adminPassword -Database 'postgres'
}

# Letters and digits only, so the password needs no escaping in SQL or a URL.
function New-Password {
    $alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789'
    $random = [Security.Cryptography.RandomNumberGenerator]::Create()
    $byte = New-Object byte[] 1
    # Bytes past the last full run of the alphabet would favour some characters.
    $limit = 256 - (256 % $alphabet.Length)
    $password = ''
    while ($password.Length -lt 32) {
        $random.GetBytes($byte)
        if ($byte[0] -lt $limit) { $password += $alphabet[$byte[0] % $alphabet.Length] }
    }
    $password
}

function Test-EnvUrl($Name) {
    $line = Get-Content $envFile | Where-Object { $_ -match "^\s*$Name\s*=" } | Select-Object -Last 1
    if (-not $line) { throw "$Name is missing from $envFile." }

    $url = [Uri]($line -replace '^[^=]*=', '').Trim().Trim('"', "'")
    $user, $password = $url.UserInfo -split ':', 2 | ForEach-Object { [Uri]::UnescapeDataString($_) }
    $database = $url.AbsolutePath.TrimStart('/')
    $urlPort = if ($url.Port -gt 0) { $url.Port } else { 5432 }

    Invoke-Sql 'SELECT 1;' -User $user -Password $password -Database $database -HostName $url.Host -HostPort $urlPort | Out-Null
    Write-Host "$Name connects to '$database'."
}

if (-not (Test-Path $psql)) {
    throw "Could not find $psql. Pass the PostgreSQL bin folder with -PgBin."
}

$writeEnv = $true
if (Test-Path $envFile) {
    Write-Host "$envFile already exists. Replacing it discards everything in it and gives the '$login' login a new password."
    $writeEnv = (Read-Host 'Replace it? (y/N)') -match '^\s*y(es)?\s*$'
}

$securePassword = Read-Host "Password for the 'postgres' user" -AsSecureString
$adminPassword = (New-Object Net.NetworkCredential('', $securePassword)).Password

$loginExists = Invoke-AdminSql "SELECT 1 FROM pg_roles WHERE rolname = '$login';"
if (-not $loginExists -and -not $writeEnv) {
    throw "The '$login' login does not exist, so the .env you kept cannot work. Run this again and replace it."
}

# Check before changing anything, so a name clash leaves everything as it was.
$missing = @()
foreach ($database in $databases.Values) {
    $owner = Invoke-AdminSql "SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname = '$database';"
    if (-not $owner) { $missing += $database }
    elseif ($owner -ne $login) {
        throw "Database '$database' already exists and belongs to '$owner'. Nothing was changed."
    }
}

if (-not $loginExists) { Invoke-AdminSql "CREATE ROLE $login;" }
Invoke-AdminSql "ALTER ROLE $login LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;"

foreach ($database in $missing) {
    Invoke-AdminSql "CREATE DATABASE $database OWNER $login;"
    Write-Host "Created database '$database'."
}

if ($writeEnv) {
    $password = New-Password
    $lines = $databases.GetEnumerator() | ForEach-Object {
        "$($_.Key)=postgresql://${login}:$password@localhost:$Port/$($_.Value)"
    }
    Invoke-AdminSql "ALTER ROLE $login PASSWORD '$password';"
    [IO.File]::WriteAllLines($envFile, [string[]]$lines)
    Write-Host "Wrote $envFile."
}

foreach ($name in $databases.Keys) { Test-EnvUrl $name }
Write-Host 'Done.'
