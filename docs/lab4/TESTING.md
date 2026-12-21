# Тестування IoT-клієнта

Тестування розділено на чотири рівні. Результати рівнів 1–3 отримано фактично (журнали в [test-results/](test-results/)); рівень 4 потребує фізичного ESP32 і **ще не виконувався**.

| Рівень | Що перевіряє | Інструмент | Статус |
|---|---|---|---|
| 1. Unit-тести (host-side) | логіка `lib/iot_core` | PlatformIO `native` + Unity | ✅ 38/38 пройдено |
| 2. Збірка прошивки | компіляція всіх модулів для ESP32 | `pio run -e esp32dev` | ✅ SUCCESS |
| 3. Інтеграційні (контрактні) тести бекенду | реальний FastAPI-застосунок отримує JSON прошивки | pytest | ✅ 3/3 контрактних + 5/5 provisioning (`tests/test_iot_provisioning.py`); весь набір 34 passed, 3 skipped |
| 4. Апаратні тести | сценарії 1–8 на ESP32 | серійний монітор + API | ⏳ не виконано |

## 1. Unit-тести (рівень 1)

Запуск (потрібен `gcc/g++` у `PATH`, напр. MSYS2 або w64devkit):
```powershell
cd iot-client
pio test -e native
```
> Під час виконання ЛР на цьому ПК g++ був відсутній, тому тести запускалися з компілятором `zig c++` через тимчасові обгортки `gcc.cmd`/`g++.cmd`. Код тестів від цього не залежить.

Фактичний результат (2026-12-21): `38 test cases: 38 succeeded` — [test-results/native_unit_tests.log](test-results/native_unit_tests.log).

| Набір | Тести | Сценарій |
|---|---|---|
| `test_delivery_logic` (12) | експонента backoff і насичення, межі jitter, класифікація 201/200/401/403/404/409/422/5xx/мережевих помилок, ACK, ISO-8601, перевірка несинхронізованого годинника | 5, 7 |
| `test_store_and_forward` (15) | формат `message_uid`, кодек запису, виявлення пошкоджень, **побайтовий збіг JSON з фікстурою контракту**, збереження `message_uid` при повторі, FIFO, видалення лише підтвердженого, відновлення після «перезавантаження», ліміт черги, помилки запису, карантин, відновлення перерваного атомарного запису, `/rej`, відновлення часу з uptime | 1–5, 7 |
| `test_config_sensors` (11) | валідація конфігурації, цикл «збереження/завантаження» як у NVS, відмова на некоректні значення, маскування секретів, валідація датчиків, округлення, антибрязкіт перемикача, переповнення `millis()`, інверсія логіки перемикача | 6, 8 |

## 2. Збірка прошивки (рівень 2)

```powershell
cd iot-client
pio run -e esp32dev
```
Результат: `SUCCESS`, RAM 14.7 % (48 212 B), Flash 79.9 % (1 047 761 B з 1 310 720 B) — [test-results/esp32_build.log](test-results/esp32_build.log). Попереджень компілятора у власному коді немає.

## 3. Контрактні тести бекенду (рівень 3)

```powershell
.venv\Scripts\python.exe -m pytest tests/test_iot_client_contract.py -v
```
| Тест | Перевіряє |
|---|---|
| `test_firmware_payload_delivery_duplicate_and_ack` | реєстрація пристрою і DEVICE-акаунта, вхід, JSON фікстури → `201`, повтор з тим самим `message_uid` → `200 duplicate` з тим самим `id`, ACK `200`, повторний ACK ідемпотентний, на сервері 1 запис і спроби `accepted, duplicate, acknowledged` |
| `test_firmware_error_classification_assumptions` | недійсний JWT → `401`, хибний пароль → `401`, некоректне значення → `422`, дані чужого пристрою → `403` |
| `test_firmware_connectivity_event` | тіло події прошивки → `201` |

Тест утиліти реєстрації: `.venv\Scripts\python.exe -m pytest tests/test_iot_provisioning.py -v` — новий пристрій і прив’язаний DEVICE-акаунт, відмова для видаленого/неактивного пристрою без змін у БД, `--reuse-existing`, `--dry-run`, зайняте ім’я.

Повний набір бекенду після змін: `34 passed, 3 skipped` (до ЛР4: `26 passed, 3 skipped`) — регресій немає. [test-results/backend_pytest.log](test-results/backend_pytest.log). Пропущені 3 тести — тести конкурентності, що вимагають PostgreSQL (`TEST_DATABASE_URL`), як і раніше.

Під час розробки контрактних тестів виявлено особливість бекенду: `collected_at` без часової зони призводить до `500` замість `422` (див. [API_INTEGRATION.md](API_INTEGRATION.md#8-відома-особливість-бекенду)).

## 4. Апаратні тести (рівень 4) — чек-лист

Підготовка: бекенд запущено з `--host 0.0.0.0`, пристрій зареєстровано (`provision_device.py`), `secrets.h` заповнено, прошивка завантажена, відкрито `pio device monitor`. Перед тестами виконати перевірку перемикача (`diag switch on`, таблиця в [HARDWARE_CONNECTIONS.md](HARDWARE_CONNECTIONS.md)).

Для кожного сценарію заповнити «Фактичний результат» і вставити знімок екрана.

### Сценарій 1 — Нормальна робота
Кроки: перемикач у «мережа доступна», скинути плату (EN).
Очікувано: `[SENSOR] DHT22 … initialized`, `BH1750 … OK`, `[WIFI] Connected`, `[MEASURE] T=… L=… stored`, `[SEND] 201 accepted`, `[ACK] … acknowledged`, `[QUEUE] Removed …, 0 left`; на сервері `GET /devices/{id}/telemetry` показує запис зі статусом `acknowledged`.
Фактичний результат: ☐ _не виконано_ · 📷 _знімок_

### Сценарій 2 — Переривання мережі
Кроки: перемикач у «мережа недоступна», зачекати 1 хв.
Очікувано: `[SWITCH] … UNAVAILABLE`, `[WIFI] Radio OFF`, `[DELIVERY] Paused`, далі лише `[MEASURE] … network=offline`, кількість `queue=` зростає, рядків `[SEND]` немає.
Фактичний результат: ☐ · 📷

### Сценарій 3 — Відновлення мережі
Кроки: повернути перемикач.
Очікувано: `[WIFI] Connected`, `[DELIVERY] Synchronizing N buffered message(s)`, серія `[SEND] 201` + `[QUEUE] Removed`, `[EVENT] synchronization_completed`; на сервері — N нових записів з `collected_at` часу вимірювання, `received_at` пізніше.
Фактичний результат: ☐ · 📷

### Сценарій 4 — Перезавантаження ESP32
Кроки: перемикач «недоступна», накопичити ≥5 повідомлень, `reboot` (або кнопка EN/вимкнення USB).
Очікувано: `[STORAGE] Recovered 5 pending message(s)`; boot # збільшився; після увімкнення мережі старі повідомлення надіслано з початковими `message_uid`.
Фактичний результат: ☐ · 📷

### Сценарій 5 — Бекенд недоступний
Кроки: перемикач «доступна», зупинити uvicorn (Ctrl+C).
Очікувано: `[RETRY] … Attempt 1, next try in ~1000–2000 ms`, далі 2–4 с, 4–8 с …; черга не зменшується; після запуску uvicorn повідомлення доставлено, у `GET /telemetry/{id}/attempts` видно `retry_delay_seconds`.
Фактичний результат: ☐ · 📷

### Сценарій 6 — Помилка датчика
Кроки: `sim sensor temp` (або від’єднати DATA DHT22), потім `sim sensor light`, `sim sensor none`.
Очікувано: `[SENSOR] INVALID reading: temperature=not_a_number …  -> not stored`; `status` показує зростання `tempErr`/`skippedInvalid`; на сервер не надходять нулі чи NaN.
Фактичний результат: ☐ · 📷

### Сценарій 7 — Повторна доставка (дублікат)
Втрату відповіді сервера на пристрої відтворити важко (потрібно розірвати з’єднання між збереженням запису і відповіддю). На пристрої перевіряється: у журналі `[RETRY]` і `[SEND] … (attempt N)` після повтору показують **той самий** `message_uid`. Дедуплікація на сервері перевіряється повторним надсиланням того самого JSON вручну:
```powershell
curl.exe -X POST http://127.0.0.1:8000/api/v1/telemetry -H "Authorization: Bearer <device JWT>" -H "Content-Type: application/json" --data "@iot-client/test/fixtures/telemetry_payload.json"
```
двічі — друга відповідь `200`, `"is_duplicate":true`, той самий `telemetry.id`. Автоматично підтверджено контрактним тестом (рівень 3).
Фактичний результат на пристрої: ☐ · 📷

### Сценарій 8 — Конфігурація
Кроки: `config set interval_ms 15000`, `config save`, `reboot`, `config show`.
Очікувано: після перезавантаження `interval_ms = 15000`, `[CONFIG] loaded from NVS`; `config set interval_ms 500` + `config save` → `not saved: interval_ms must be within 2000..3600000`.
Фактичний результат: ☐ · 📷

## 5. Обмеження перевірки

* Фізичні тести, перевірка контактів перемикача і наявності pull-up на DHT22 не виконувались (обладнання не було підключене до ПК під час розробки).
* Unit-тести не перевіряють драйвери Arduino (LittleFS, WiFi, HTTPClient) — вони перевіряються апаратними сценаріями.
* Контрактні тести використовують SQLite замість PostgreSQL (як і інші тести проєкту).
