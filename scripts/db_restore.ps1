# Restores a backup into a NEW database, so the current data is never overwritten.
# Usage: .\scripts\db_restore.ps1 -BackupFile .\backups\iot_20261224_120000.dump [-Database iot_restored]
param(
    [Parameter(Mandatory)][string]$BackupFile,
    [ValidatePattern('^[a-z_][a-z0-9_]{0,62}$')][string]$Database = "iot_restore_$(Get-Date -Format yyyyMMdd_HHmmss)"
)
$ErrorActionPreference = 'Stop'
$file = (Resolve-Path $BackupFile).Path
docker compose cp $file db:/tmp/restore.dump
if ($LASTEXITCODE -ne 0) { throw 'Copying the backup failed' }
# createdb fails if the database already exists, which protects existing data.
docker compose exec -T -e "TARGET=$Database" db sh -c 'createdb -U "$POSTGRES_USER" "$TARGET" && pg_restore -U "$POSTGRES_USER" -d "$TARGET" --exit-on-error --no-owner /tmp/restore.dump; code=$?; rm -f /tmp/restore.dump; exit $code'
if ($LASTEXITCODE -ne 0) { throw 'Restore failed' }
docker compose exec -T -e "TARGET=$Database" db sh -c 'psql -U "$POSTGRES_USER" -d "$TARGET" -c "SELECT (SELECT version_num FROM alembic_version) AS revision, (SELECT count(*) FROM devices) AS devices, (SELECT count(*) FROM telemetry_messages) AS messages, (SELECT count(*) FROM delivery_attempts) AS attempts"'
Write-Host "Restored into '$Database'. To switch to it, set POSTGRES_DB=$Database in .env and run: docker compose up -d"
