$ErrorActionPreference = 'Stop'
$pgBase = Join-Path $env:LOCALAPPDATA 'PostgreSQL\17'
$pgBin = Join-Path $pgBase 'pgsql\bin'
$pgData = Join-Path $pgBase 'data'
$pgCtl = Join-Path $pgBin 'pg_ctl.exe'

if (-not (Test-Path (Join-Path $pgData 'PG_VERSION'))) {
    Write-Output "No initialized PostgreSQL cluster found at $pgData"
    exit 0
}

& $pgCtl status -D $pgData *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Output "PostgreSQL 17 is already stopped."
    exit 0
}

& $pgCtl stop -D $pgData -m fast
if ($LASTEXITCODE -ne 0) {
    throw "Failed to stop PostgreSQL cleanly."
}
Write-Output "PostgreSQL 17 stopped cleanly."
