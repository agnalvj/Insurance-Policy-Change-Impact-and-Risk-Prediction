$ErrorActionPreference = 'Stop'
$pgBase = Join-Path $env:LOCALAPPDATA 'PostgreSQL\17'
$pgBin = Join-Path $pgBase 'pgsql\bin'
$pgData = Join-Path $pgBase 'data'
$pgLog = Join-Path $pgBase 'postgres.log'

$pgCtl = Join-Path $pgBin 'pg_ctl.exe'
$pgReady = Join-Path $pgBin 'pg_isready.exe'

if (-not (Test-Path (Join-Path $pgData 'PG_VERSION'))) {
    throw "PostgreSQL cluster not initialized at $pgData"
}

& $pgCtl status -D $pgData *> $null
if ($LASTEXITCODE -eq 0) {
    Write-Output "PostgreSQL 17 is already running."
} else {
    Write-Output "Starting PostgreSQL 17..."
    & $pgCtl start -D $pgData -l $pgLog -w
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to start PostgreSQL. Check log: $pgLog"
    }
}

for ($i = 0; $i -lt 20; $i++) {
    & $pgReady -h 127.0.0.1 -p 5432 *> $null
    if ($LASTEXITCODE -eq 0) {
        Write-Output "PostgreSQL 17 is ready on 127.0.0.1:5432"
        exit 0
    }
    Start-Sleep -Milliseconds 500
}
throw "PostgreSQL did not become ready on 127.0.0.1:5432"
