# BLE Data Mule protocol, version 1

The protocol lets the Android application collect buffered measurements from an ESP32 while the node has no network and
send them to the server later. The firmware had no BLE before Laboratory Work No. 5, so the format was designed from
scratch; the random 128-bit UUIDs do not collide with standard Bluetooth SIG services.

| Side | Implementation |
|---|---|
| ESP32, protocol | `iot-client/lib/iot_core/src/mule_protocol.{h,cpp}`, `sha256.{h,cpp}` |
| ESP32, GATT | `iot-client/src/ble_mule_service.cpp` (`esp32dev_ble` build only) |
| Android, protocol | `android/core/src/main/kotlin/ua/nure/iotmule/core/MuleProtocol.kt`, `DeviceCollector.kt` |
| Android, GATT | `android/app/src/main/kotlin/ua/nure/iotmule/ble/AndroidBleLink.kt` |

**Verification status.** Both protocol implementations were tested against each other on a computer through a simulator
built from the firmware source code. The exchange between a physical ESP32 and a phone has **not been verified**
(`HARDWARE VERIFICATION REQUIRED`).

## 1. Retention rule

A record is deleted from LittleFS **only** after the `CONFIRM` command, that is, once the server has stored and
acknowledged the message. `RECEIVED` only means that a copy is in the phone's database: if the phone is lost, the data
remains on the ESP32. If Wi-Fi returns in the meantime, the node sends the same record itself, and the server recognizes
the second copy by its `message_uid`.

## 2. GATT

Service `5f6d0001-9a3b-4c57-8e21-7c4a1b90d2e6`

| Characteristic | UUID | Access | Purpose |
|---|---|---|---|
| INFO | `5f6d0002-…` | read | JSON `{"proto":1,"uid":"…","pending":12,"nonce":"<32 hex>"}` |
| CONTROL | `5f6d0003-…` | write with response | phone commands |
| DATA | `5f6d0004-…` | notify | ESP32 frames |

The ESP32 advertises the service while the network is unavailable and accepts one connection. The INFO value is empty
until a new `nonce` appears, so the phone repeats the read.

## 3. Phone commands (CONTROL)

All integers are little-endian.

| Code | Name | Data | Response |
|---|---|---|---|
| `01` | AUTH | proof[16] | RESULT |
| `02` | LIST | after_key u32, limit u16 (at most 50) | CHUNK… , LIST_END |
| `03` | RESEND | key u32 | CHUNK… or RESULT with an error |
| `04` | RECEIVED | key u32, uid_digest[8] | RESULT |
| `05` | CONFIRM | key u32, uid_digest[8] | RESULT, record deleted |

`proof` is the first 16 bytes of HMAC-SHA-256(key, `"iot-mule-v1"` ‖ nonce ‖ device_uid).
`uid_digest` is the first 8 bytes of SHA-256(message_uid). It is needed because after a reboot with an empty queue the
keys start over: without it, a late confirmation could delete a different message.

## 4. ESP32 frames (DATA)

| Code | Name | Data |
|---|---|---|
| `81` | CHUNK | key u32, index u8, count u8, part of the body |
| `82` | LIST_END | sent u16, remaining u16, last_key u32, untimed u16 |
| `83` | RESULT | command u8, status u8, key u32 |

The record body is JSON in the `POST /api/v1/telemetry` format with `"source":"android_sync"`, followed by 4 bytes of
CRC-32. The frame length does not exceed `ATT_MTU − 3`; the protocol also works with the minimum MTU of 23.

RESULT statuses: `0` success, `1` authentication required, `2` invalid command, `3` no such record, `4` the key belongs
to another message, `5` transfer in progress, `6` file system error.

## 5. Sequence

1. The phone finds the device by the service UUID, connects, negotiates the MTU and enables notifications.
2. It reads INFO, compares `uid` with the QR code and sends AUTH.
3. It sends CONFIRM for the messages the server has already stored since the previous visit.
4. It sends LIST; the ESP32 transfers the records in chunks and ends the page with a LIST_END frame.
5. The phone assembles the chunks, checks the CRC-32 and, if needed, repeats the request with RESEND (up to 3 times).
6. It stores the record in Room and only then sends RECEIVED.
7. When the Internet is available, it creates a session with `POST /api/v1/sync/sessions`, sends the messages,
   acknowledges each one through `POST /telemetry/{id}/ack` and completes the session.
8. On the next visit it performs step 3, and the ESP32 frees space in the queue.

## 6. Failure handling

| Event | Behaviour |
|---|---|
| a chunk is lost or damaged | RESEND; after three failures the record waits for the next visit |
| the connection is lost | what the phone has stored is kept; the next visit skips the `message_uid` values already known |
| no Internet | the messages are `PENDING`; WorkManager repeats the transfer when the network appears |
| the server response is lost | the repeated transfer returns `duplicate`, no second record is created |
| the measurement time is unknown | the record is not transferred and is counted in `untimed`: `collected_at` must not be invented |

## 7. Security and limitations

The key (16 random bytes) is created on the first firmware start, stored in a separate NVS namespace and printed only by
the `ble pairing` command in the serial console. The QR code text is `iotmule:1:<device_uid>:<32 hex>`.
On the phone the key is encrypted with an Android Keystore key. The one-time `nonce` prevents an intercepted
authentication from being replayed.

The protocol does not encrypt the channel: a nearby third-party receiver can read the temperature and light level, and
an active attacker can interfere with an already authenticated connection. Industrial use requires BLE Secure Connections.
