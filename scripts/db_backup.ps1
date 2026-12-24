# Creates a compressed PostgreSQL backup in .\backups (git-ignored). Usage: .\scripts\db_backup.ps1
param([string]$OutputDir = "$PSScriptRoot\..\backups")
$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Force $OutputDir | Out-Null
$name = "iot_{0:yyyyMMdd_HHmmss}.dump" -f (Get-Date)
# The dump is written inside the container and copied out: a PowerShell pipe would corrupt binary data.
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc -f /tmp/backup.dump && pg_restore -l /tmp/backup.dump > /dev/null'
if ($LASTEXITCODE -ne 0) { throw 'pg_dump failed' }
docker compose cp db:/tmp/backup.dump (Join-Path $OutputDir $name)
if ($LASTEXITCODE -ne 0) { throw 'Copying the backup failed' }
docker compose exec -T db rm -f /tmp/backup.dump
Get-Item (Join-Path $OutputDir $name) | Select-Object FullName, Length
