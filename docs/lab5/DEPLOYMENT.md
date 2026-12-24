# Deployment

All commands are run in PowerShell from the repository root.

## 1. Prerequisites

| Component | Required |
|---|---|
| Database, API, web client | Docker Desktop with Compose v2, Python 3.11+ (only for `init_env.py`) |
| ESP32 | PlatformIO, USB driver for the board |
| Android | JDK 17+, Android SDK (platform 37), a phone with Android 8+ and BLE |

## 2. Server and web client

1. Create `.env` with random secrets. If the file already exists, only the missing secrets are added, and their values
   are not printed.

   ```powershell
   python scripts/init_env.py
   ```

2. Build the images and wait until all services are ready. Alembic migrations run when `api` starts.

   ```powershell
   docker compose up -d --build --wait
   ```

3. Check the status.

   ```powershell
   docker compose ps
   ```

   ```powershell
   Invoke-RestMethod http://localhost:3000/ready
   ```

4. Create the first administrator (new database only). There are no default passwords: the script asks for one.

   ```powershell
   docker compose exec api python -m scripts.create_admin
   ```

   The optional demonstration accounts `demo-operator` and `demo-viewer` are created by
   `python -m scripts.bootstrap_accounts` from passwords set in environment variables (see the script header).

| Address | Purpose |
|---|---|
| `http://localhost:3000` | web client |
| `http://localhost:8000/docs` | Swagger UI |
| `http://localhost:8000/health`, `/ready` | the process is running; the database is available and migrations are applied |

Running the same commands again is safe: the data is kept in the `lab1_postgres_data` volume. **Do not use**
`docker compose down -v`: the `-v` flag deletes the volume with all the data.

### Access from the local network

The ESP32 and the phone use the computer's IP address, not `localhost`:

```powershell
Get-NetIPAddress -AddressFamily IPv4 | Where-Object PrefixOrigin -eq Dhcp | Select-Object InterfaceAlias, IPAddress
```

A phone in the same network must be able to open `http://<IP>:8000/health`. If it cannot, allow Docker Desktop in
Windows Firewall for the private network. PostgreSQL is deliberately not reachable from the network.

## 3. Daily operations

| Action | Command |
|---|---|
| start | `docker compose up -d --wait` |
| stop and keep the data | `docker compose down` |
| status | `docker compose ps` |
| logs | `docker compose logs -f --tail 50 api` |
| API errors only | `docker compose logs --no-log-prefix api \| Select-String '"level": "ERROR"'` |
| current migration | `docker compose exec api alembic current` |
| backup | `.\scripts\db_backup.ps1` |
| restore | `.\scripts\db_restore.ps1 -BackupFile .\backups\<file>.dump` |

A restore always goes to a **new** database, so the current data is not overwritten; the script prints how to switch to
it. Backups contain password hashes, so the `backups/` directory is excluded from Git.

The “System status” page of the web client shows the same to the user: the state of the API, database and migrations;
“Overview” shows the communication channels of the devices. The API log is JSON with the fields `request_id`, `status`
and `duration_ms`; request bodies and tokens are not logged.

## 4. ESP32 IoT client

1. Register the device and its account (if they do not exist yet):

   ```powershell
   python iot-client/tools/provision_device.py --api http://127.0.0.1:8000/api/v1 --device-uid ESP32-NODE-68 --username esp32-node-68
   ```

2. Copy `iot-client/include/secrets.example.h` to `secrets.h` and enter the Wi-Fi settings, the address
   `http://<computer IP>:8000/api/v1` and the account credentials.

3. Build and flash. Flashing the code does not erase LittleFS, so the stored queue is kept.

   ```powershell
   & "$env:USERPROFILE\.platformio\penv\Scripts\platformio.exe" run -d iot-client -e esp32dev -t upload
   ```

   ```powershell
   & "$env:USERPROFILE\.platformio\penv\Scripts\platformio.exe" device monitor -b 115200
   ```

   Do not run `-t uploadfs` or `-t erase`: they destroy the queue.

The firmware with Data Mule support is `-e esp32dev_ble`. The partition table is the same. It takes up 96.9 % of the
application partition (the regular build takes 80.2 %), so add features to both builds with care. The console command
`ble pairing` shows the key for the QR code.

## 5. Android client

> State as of 24.12.2026: the APK is built, its signature is valid and Lint reports no errors. Version 1.1.0 on a phone
> and the BLE exchange with a physical ESP32 have **not been verified yet**.

1. The required SDK packages are `platforms;android-37.0`, `build-tools;36.0.0` and `platform-tools`. The SDK path is set
   in `android/local.properties` (`sdk.dir=…`); this is already done on this computer. Gradle does not download SDK
   packages by itself (`android.builder.sdkDownload=false`), so that licences are not accepted without the user's knowledge.
2. Build and install:

   ```powershell
   .\android\gradlew.bat -p android :app:assembleDebug
   ```

   ```powershell
   & "$env:USERPROFILE\Android\Sdk\platform-tools\adb.exe" install -r android\app\build\outputs\apk\debug\app-debug.apk
   ```

3. On the first start, sign in with the API address and an account with the `operator` role; the application keeps it
   encrypted. Scan the device QR code, tap “Read over BLE”, then “Send to server”. The account icon opens the server
   settings and signs out.

Create the QR code from the `ble pairing` text with any **local** generator: the text contains the key, so do not enter
it on third-party websites. It can also be typed in manually instead of scanning.

## 6. Isolated test stack

A separate Compose project has its own network and volume, so the main data does not change:

```powershell
python scripts/init_env.py test.env
```

In `test.env` set `API_PORT=18000`, `WEB_PORT=13000`, `POSTGRES_PORT=15432`, then run:

```powershell
docker compose -p iotlab5e2e --env-file test.env up -d --build --wait
```

## 7. Common problems

| Symptom | Cause and action |
|---|---|
| `Set JWT_SECRET_KEY in .env` | run `python scripts/init_env.py` |
| `Can't locate revision` in the `api` log | the image is older than the database: `docker compose up -d --build` |
| port already in use | change `WEB_PORT`, `API_PORT` or `POSTGRES_PORT` in `.env` |
| `/ready` returns 503 | the `database` and `schema_revision` fields point to the cause |
| the web client shows 502 | `api` is stopped or still starting |
| the ESP32 gets `connection refused` | `api_url` contains `localhost` or an old IP address of the computer |
