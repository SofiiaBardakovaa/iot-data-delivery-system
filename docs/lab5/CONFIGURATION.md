# Configuration

## 1. Server: `.env`

`python scripts/init_env.py` creates the file from `.env.example`; it is not committed to Git.

| Variable | Purpose | Default |
|---|---|---|
| `POSTGRES_PASSWORD` | database password | required, generated |
| `JWT_SECRET_KEY` | token signature | required, generated |
| `POSTGRES_DB`, `POSTGRES_USER` | database name and user | `iot_delivery_db`, `iot_user` |
| `WEB_PORT`, `API_PORT`, `POSTGRES_PORT` | ports on the computer | 3000, 8000, 5432 (127.0.0.1 only) |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | token lifetime | 60 |
| `LOG_LEVEL` | logging level | `INFO` |
| `LLM_PROVIDER_URL`, `LLM_MODEL_NAME`, `LLM_API_KEY` | LLM, optional | empty: the feature is disabled |

Changing `POSTGRES_PASSWORD` in `.env` does not change the password of an existing database. Changing `JWT_SECRET_KEY`
ends all sessions; the ESP32 signs in again by itself after a 401 response.

In the `production` mode set by Compose, the application does not start with a default or too short secret.
Operational thresholds (delay, queue, batch size) are stored in the database and changed on the “Settings” page.

## 2. API address for each client

| Client | Address |
|---|---|
| Web client in the browser | relative path `/api/v1`, nginx forwards the request to `api` |
| nginx inside Docker | `http://api:8000` |
| `api` to the database in Docker | `db:5432` |
| Backend without Docker | `localhost:5432` |
| Vite during development (`npm run dev`) | `http://localhost:5173`, proxy to `localhost:8000` |
| ESP32 and Android | `http://<computer IP in the network>:8000/api/v1` |

On the ESP32, `localhost` means the ESP32 itself, so it never works there.

## 3. ESP32

The initial values come from `include/secrets.h`; later changes are stored in NVS. Console commands (115200 baud):

```text
config show
config set api_url http://192.168.0.10:8000/api/v1
config save
reboot
```

| Key | Purpose |
|---|---|
| `wifi_ssid`, `wifi_pass` | Wi-Fi network |
| `api_url` | API address |
| `device_uid`, `device_user`, `device_pass` | device identity |
| `interval_ms` | measurement interval |
| `retry_base_ms`, `retry_max_ms` | limits of the pause between retries |
| `max_queue` | local queue capacity |
| `switch_enabled`, `switch_online_level` | connection loss simulation switch |

Passwords are hidden in `config show`, in the echo of typed commands and in error messages. `config save` validates the values before writing. `reboot` and `config reset` do not
delete the queue. The `ble` and `ble pairing` commands exist only in the `esp32dev_ble` build.

## 4. Android

The API address, username and password are entered in the application; there are no built-in values. The password and
device keys are encrypted with an Android Keystore key. Permissions: `BLUETOOTH_SCAN`, `BLUETOOTH_CONNECT` (Android 12+)
or precise location (Android 8–11, a system requirement for BLE scanning), and the camera, for the QR code only.

The application allows HTTP because the laboratory server runs in a local network without TLS. A public server requires
HTTPS and `cleartextTrafficPermitted="false"` in `network_security.xml`.
