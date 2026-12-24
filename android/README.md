# Android BLE Data Mule

* `core/` – protocol, reading the ESP32, HTTP client and synchronization. Pure Kotlin, tested without the Android SDK.
* `app/` – Room, BLE, WorkManager, QR scanner and user interface (Compose). Requires the Android SDK.

The account is entered once (`AccountScreen`), checked by the server and stored with an Android Keystore key
(`SettingsStore`); the rules are in `core` (`AccountManager`). The pairing key and the password are never logged.

Core tests together with the simulator built from the firmware code (from the repository root):

```powershell
docker build -f android/test.Dockerfile -t iot-mule-core-test .; docker run --rm iot-mule-core-test
```

Protocol: [`docs/lab5/BLE_PROTOCOL.md`](../docs/lab5/BLE_PROTOCOL.md). Build and installation:
[`docs/lab5/DEPLOYMENT.md`](../docs/lab5/DEPLOYMENT.md), section 5.
