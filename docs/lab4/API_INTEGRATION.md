# Інтеграція IoT-клієнта з серверною частиною

Усі формати нижче звірено з вихідним кодом бекенду (`app/api/v1/*.py`, `app/schemas/*.py`) і перевірено контрактними тестами `tests/test_iot_client_contract.py`. Серверний код у ЛР4 **не змінювався**.

## 1. Підготовка: пристрій і DEVICE-акаунт

1. Запустити бекенд так, щоб він був доступний у локальній мережі:
   ```powershell
   .venv\Scripts\uvicorn.exe app.main:app --host 0.0.0.0 --port 8000
   ```
2. Створити (якщо ще немає) адміністратора: `python scripts/create_admin.py`.
3. Зареєструвати пристрій і DEVICE-акаунт (утиліта використовує лише наявні ендпоїнти):
   ```powershell
   python iot-client/tools/provision_device.py --api http://127.0.0.1:8000/api/v1 --device-uid ESP32-NODE-67 --username esp32-node-67
   ```
   Утиліта виконує: `POST /auth/login` (адмін, роль `admin` обов’язкова) → попередні перевірки лише читанням (`GET /admin/users` — ім’я вільне; `GET /devices?include_deleted=true` — стан `device_uid`) → `POST /devices` → `POST /admin/users` → перевірочний `POST /auth/login` (device) і виводить значення для `secrets.h`.

   Тіло `POST /api/v1/admin/users` (схема `UserCreate`, `app/schemas/admin.py`; доступ лише ADMIN):
   ```json
   {"username":"esp32-node-67","email":"esp32-node-67@iot.local","full_name":"Device account for ESP32-NODE-67",
    "password":"<8–128 символів>","role":"device","device_id":"<UUID пристрою з відповіді POST /devices>"}
   ```
   Правила утиліти: старі пристрої ніколи не змінюються, не відновлюються й не видаляються. Якщо `device_uid` уже існує і він видалений (`is_deleted=true`) або має статус, відмінний від `active`, утиліта зупиняється без змін (бекенд на `POST /admin/users` з `device_id` видаленого пристрою повертає **404** `Target device … was not found`, `app/services/admin_service.py`). Наявний активний пристрій використовується лише з прапорцем `--reuse-existing`. `--dry-run` виконує лише перевірки. Сценарії покриває `tests/test_iot_provisioning.py`.
4. Вказати у `secrets.h` або через консоль (`config set …`) адресу `http://<IP-комп’ютера>:8000/api/v1` (не `localhost`!). Відкрити порт 8000 у брандмауері Windows для приватної мережі.

## 2. Автентифікація

```http
POST /api/v1/auth/login
Content-Type: application/json

{"username":"esp32-node-01","password":"********"}
```
Відповідь `200`:
```json
{"access_token":"eyJ...","token_type":"bearer","expires_in":3600,
 "user":{"id":"…","username":"esp32-node-01","role":"device","device_id":"<UUID пристрою>", "...": "..."}}
```
Прошивка зберігає `access_token` у RAM і `user.device_id` (потрібен для `/devices/{id}/events`). Токен оновлюється за 60 с до закінчення `expires_in` та після будь-якої відповіді `401`.

## 3. Надсилання телеметрії

```http
POST /api/v1/telemetry
Authorization: Bearer eyJ...
Content-Type: application/json
```
Перша спроба (саме цей JSON формує `buildTelemetryPayload()`, фікстура `iot-client/test/fixtures/telemetry_payload.json`):
```json
{"message_uid":"ESP32-NODE-01-1a2b3c4d-7-1","device_uid":"ESP32-NODE-01","temperature":22.5,
 "light_level":301.25,"priority":"normal","source":"esp32_direct",
 "collected_at":"2026-12-21T10:00:00Z","attempt_number":1}
```
Повторна спроба того ж повідомлення (той самий `message_uid`):
```json
{"message_uid":"ESP32-NODE-01-1a2b3c4d-7-1", "...": "...", "attempt_number":3,"retry_delay_seconds":4.321}
```

### Формат `message_uid`

`<device_uid>-<install_id 8 hex>-<boot_count>-<seq>`:
* `boot_count` — лічильник завантажень у NVS (простір `iotsys`, не скидається командою `config reset`);
* `seq` — номер вимірювання в межах завантаження;
* `install_id` — випадкове 32-бітне число, створюється при першому старті після повного стирання флеш-пам’яті. Без нього після стирання лічильник почався б з 1, і нові повідомлення сервер прийняв би за дублікати (бекенд вимагає **глобальної** унікальності `message_uid`).

### Відповіді та дії прошивки (`classifySubmitResponse`)

| Відповідь | Значення на сервері | Дія ESP32 |
|---|---|---|
| `201` `{"status":"accepted","is_duplicate":false,"telemetry":{"id":…}}` | новий запис | ACK → видалити з LittleFS |
| `200` `{"status":"duplicate","is_duplicate":true,"telemetry":{"id":…}}` | вже збережено раніше | ACK → видалити з LittleFS |
| `2xx` без очікуваних полів | невідомо | тимчасова помилка, повтор |
| `401` | токен прострочений/недійсний | новий вхід, повтор того ж повідомлення |
| `403`, `404`, `409`, інші `4xx` | пристрій не прив’язаний/не зареєстрований/деактивований, помилковий URL | пауза 60 с, **дані зберігаються** |
| `400`, `422` | дані непридатні | перенесення у `/rej` (не видаляється) |
| помилка мережі, тайм-аут, `408`, `429`, `5xx` | — | `failedAttempts+1`, затримка backoff + jitter |

Помилки бекенду мають формат `{"error":{"code":"…","message":"…"}}`; текст `message` виводиться в журнал.

## 4. Підтвердження (ACK)

```http
POST /api/v1/telemetry/{telemetry.id}/ack
Authorization: Bearer eyJ...

{"note":"ESP32 confirmed delivery"}
```
Відповідь `200`: `{"message":"…","already_acknowledged":false,"telemetry":{"delivery_status":"acknowledged",…}}`.

Локальна копія видаляється **лише після успішного ACK** (за `ack_enabled=true`). Якщо ACK не вдався, повідомлення залишається у черзі; наступна спроба отримає `200 duplicate` з тим самим `telemetry.id` і повторить ACK (ідемпотентний — `already_acknowledged:true`). За `ack_enabled=false` підтвердженням вважається `201/200`.

## 5. Події з’єднання (діагностика, best effort)

```http
POST /api/v1/devices/{device_id}/events
{"event_type":"connected","occurred_at":"2026-12-21T10:00:00Z",
 "description":"ESP32 Wi-Fi connected","metadata":{"buffered_messages":5,"boot_id":7}}
```
Типи: `connected`, `disconnected` (надсилається після відновлення з часом фактичного відключення), `synchronization_started`, `synchronization_completed`. Події не зберігаються на флеш — їх втрата не впливає на телеметрію.

## 6. Перевірка на сервері

* `GET /api/v1/devices/{id}/telemetry` — збережені повідомлення.
* `GET /api/v1/telemetry/{id}/attempts` — історія спроб (`accepted`, `duplicate`, `acknowledged`, `retry_delay_seconds`).
* `GET /api/v1/devices/{id}/events` — події з’єднання.
* `GET /api/v1/devices/{id}/delivery-status` — статистика доставки.

(Ці маршрути вимагають ролі admin/operator/viewer.)

## 7. HTTPS

URL `https://…` підтримується через `WiFiClientSecure`. Потрібно задати `SECRET_BACKEND_ROOT_CA` (PEM). Без сертифіката запит не виконується; вимкнення перевірки можливе тільки явним прапорцем `-DIOT_ALLOW_INSECURE_TLS` (лише для лабораторних випробувань).

## 8. Відома особливість бекенду

Значення `collected_at` без часової зони спричиняє помилку серіалізації в обробнику `RequestValidationError` (відповідь `500` замість `422`). Прошивка завжди надсилає UTC із суфіксом `Z`, тому це не впливає на клієнт. Виправлення бекенду поза межами ЛР4.
