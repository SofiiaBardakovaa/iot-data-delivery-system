# Специфікація REST API

Базовий префікс API: `/api/v1`  
Формат обміну: `application/json` (UTF-8)  
Інтерактивна документація OpenAPI:
- Swagger UI: `GET /docs`
- ReDoc: `GET /redoc`
- Схема OpenAPI JSON: `GET /openapi.json`

---

## 1. Єдиний формат помилок і HTTP-статуси

Усі помилки (4xx/5xx) повертаються у стандартизованому конверті:

```json
{
  "error": {
    "code": "not_found",
    "message": "Unknown device 'ESP32-999'. Register the device before sending telemetry."
  }
}
```

Використовувані HTTP-статуси:
- `200 OK` — успішне отримання, оновлення, ACK, пакетна обробка або ідемпотентний дублікат;
- `201 Created` — створення нового пристрою, нового повідомлення телеметрії, події чи сесії синхронізації;
- `204 No Content` — успішна деактивація пристрою;
- `400 Bad Request` — порушення бізнес-інваріантів (напр. невідповідність пристрою у сесії);
- `404 Not Found` — невідомий пристрій, повідомлення або сесія синхронізації;
- `409 Conflict` — повторна реєстрація `device_uid` або спроба надіслати дані від деактивованого пристрою;
- `422 Unprocessable Entity` — невалідний UUID, вихід сенсорних значень за межі, невідомий статус/пріоритет, порожній пакет або відсутній часовий пояс у timestamp;
- `500 Internal Server Error` — помилка підключення до БД або непередбачена серверна помилка.

---

## 2. Ендпоїнти пристроїв (`Devices`)

### 2.1 `GET /api/v1/devices`
Отримати список зареєстрованих пристроїв із пагінацією та сортуванням.
- Query-параметри: `status` (`active|inactive|offline|maintenance|deactivated`), `include_deleted` (`bool`), `limit` (`1..200`), `offset` (`>=0`), `sort_by`, `sort_order` (`asc|desc`).

### 2.2 `POST /api/v1/devices`
Зареєструвати новий вузол ESP32 (`201 Created`).

**Приклад запиту:**
```json
{
  "device_uid": "ESP32-NODE-01",
  "name": "Greenhouse Telemetry Node 1",
  "description": "ESP32 with temperature & light sensors and Wi-Fi switch",
  "device_type": "esp32",
  "status": "active"
}
```

**Приклад відповіді (`201 Created`):**
```json
{
  "id": "b1a74d8c-2d5f-4e64-9a4b-6f2a2d7e5c01",
  "device_uid": "ESP32-NODE-01",
  "name": "Greenhouse Telemetry Node 1",
  "description": "ESP32 with temperature & light sensors and Wi-Fi switch",
  "device_type": "esp32",
  "status": "active",
  "is_deleted": false,
  "created_at": "2026-12-15T16:00:00Z",
  "updated_at": "2026-12-15T16:00:00Z",
  "last_seen_at": null
}
```

### 2.3 `GET /api/v1/devices/{device_id}`
Отримати деталі пристрою за UUID.

### 2.4 `PUT /api/v1/devices/{device_id}`
Оновити назву, опис, тип або статус пристрою.

### 2.5 `DELETE /api/v1/devices/{device_id}`
М’яка деактивація пристрою (`204 No Content`). Повідомлення, події та статистика зберігаються в БД для аудиту.

---

## 3. Ендпоїнти телеметрії (`Telemetry`)

### 3.1 `POST /api/v1/telemetry`
Надіслати одне повідомлення телеметрії (з ESP32 або Android).
- Можна передавати `device_id` (UUID) або `device_uid` (рядок з прошивки/QR-коду).
- `collected_at` обов’язково містить часовий пояс (напр. `Z` або `+02:00`).
- За нового `message_uid` повертає `201 Created` (`status: "accepted"`, `is_duplicate: false`).
- За повторного `message_uid` повертає `200 OK` (`status: "duplicate"`, `is_duplicate: true`) без створення дубліката в `telemetry_messages` та з фіксацією спроби `duplicate` у `delivery_attempts`.

**Приклад запиту:**
```json
{
  "message_uid": "esp32-01-20261215-0001",
  "device_uid": "ESP32-NODE-01",
  "temperature": 24.1,
  "light_level": 512.0,
  "priority": "high",
  "source": "esp32_direct",
  "collected_at": "2026-12-15T16:30:00Z",
  "retry_delay_seconds": 4.2
}
```

**Приклад відповіді (`201 Created`):**
```json
{
  "status": "accepted",
  "is_duplicate": false,
  "message": "Telemetry message accepted and stored.",
  "telemetry": {
    "id": "e62f3b58-9c12-432b-b3b8-97a29b4a0c10",
    "message_uid": "esp32-01-20261215-0001",
    "device_id": "b1a74d8c-2d5f-4e64-9a4b-6f2a2d7e5c01",
    "sync_session_id": null,
    "temperature": 24.1,
    "light_level": 512.0,
    "priority": "high",
    "delivery_status": "received",
    "source": "esp32_direct",
    "collected_at": "2026-12-15T16:30:00Z",
    "received_at": "2026-12-15T16:34:12Z",
    "acknowledged_at": null,
    "created_at": "2026-12-15T16:34:12Z"
  }
}
```

### 3.2 `POST /api/v1/telemetry/batch`
Пакетне завантаження повідомлень. Кожен елемент обробляється в ізольованому `SAVEPOINT` і отримує окремий результат (`accepted`, `duplicate` або `rejected`). Порожній список `messages: []` відхиляється з кодом `422`.

### 3.3 `GET /api/v1/telemetry` та `GET /api/v1/devices/{device_id}/telemetry`
Фільтрований список повідомлень телеметрії.
- Фільтри: `device_id`, `delivery_status` (`pending|received|acknowledged|failed`), `priority` (`low|normal|high|critical`), `source` (`esp32_direct|android_sync`), `collected_from`, `collected_to`, `received_from`, `received_to`.
- Пагінація та сортування: `limit`, `offset`, `sort_by`, `sort_order`.

### 3.4 `GET /api/v1/telemetry/{message_id}`
Отримати окреме повідомлення телеметрії за UUID.

---

## 4. Підтвердження (`ACK`) та відстеження спроб доставки

### 4.1 `POST /api/v1/telemetry/{message_id}/ack`
Підтвердити успішну обробку збереженого повідомлення (`delivery_status` → `acknowledged`, записується `acknowledged_at` і додається запис у `delivery_attempts` з результатом `acknowledged`).

### 4.2 `GET /api/v1/telemetry/{message_id}/attempts`
Отримати історію спроб передавання та підтвердження для повідомлення.

### 4.3 `GET /api/v1/devices/{device_id}/delivery-status`
Отримати агреговану статистику доставки для пристрою (кількість за статусами, кількість спроб, повторних спроб, середню затримку доставки в секундах).

---

## 5. Події з’єднання (`Connection Events`)

### 5.1 `POST /api/v1/devices/{device_id}/events`
Зафіксувати подію мережевого каналу (`connected`, `disconnected`, `retry_started`, `synchronization_started`, `synchronization_completed`, `synchronization_failed`). Подія `disconnected` автоматично переводить статус пристрою в `offline`, а `connected` — у `active` (якщо пристрій не в режимі `maintenance`).

**Приклад запиту:**
```json
{
  "event_type": "disconnected",
  "occurred_at": "2026-12-15T16:28:00Z",
  "description": "Wi-Fi switched off via hardware switch; buffering to LittleFS",
  "metadata": {
    "buffered_messages": 5,
    "channel": "wifi_2_4ghz"
  }
}
```

### 5.2 `GET /api/v1/devices/{device_id}/events`
Отримати журнал подій пристрою з фільтрацією за `event_type`, `occurred_from`, `occurred_to`.

---

## 6. Синхронізація через Android (`Synchronization`)

- `POST /api/v1/sync/sessions` — створити сесію синхронізації (за `device_id` або `device_uid` + `client_identifier`).
- `POST /api/v1/sync/sessions/{session_id}/messages` — завантажити буферизовані через BLE повідомлення в межах сесії з автоматичною дедуплікацією за `message_uid`.
- `GET /api/v1/sync/sessions/{session_id}` — переглянути лічильники (`messages_received`, `messages_synchronized`, `messages_duplicated`) та статус сесії.
- `POST /api/v1/sync/sessions/{session_id}/complete` — завершити сесію (`completed`, `partial`, `failed`) і записати відповідну подію з’єднання.

---

## 7. Панель моніторингу та статистика (`Dashboard`)

- `GET /api/v1/dashboard/overview` — загальний стан системи (кількість активних/офлайн пристроїв, повідомлення за статусами, спроби доставки, події, сесії).
- `GET /api/v1/dashboard/queues` — розбивка черг за пріоритетами (`critical`, `high`, `normal`, `low`) та по кожному пристрою.
- `GET /api/v1/dashboard/statistics` — середня/мінімальна/максимальна температура, середня/максимальна освітленість, розбивка за джерелами (`esp32_direct` / `android_sync`), середня та максимальна затримка доставки.
- `GET /api/v1/dashboard/devices/{device_id}` — детальна картка пристрою: метадані, статистика доставки, останні події та останні сесії синхронізації.

---

## 8. Моделювання відмов зв’язку

Згідно з архітектурою Vision & Scope, переривання мережі моделюється **безпосередньо на вузлі ESP32** (апаратним перемикачем Wi-Fi), тому сервер не містить окремих ендпоїнтів примусового відключення, щоб не створювати конфліктуючих механізмів. Натомість сервер фіксує всі фактичні події відключення, повторного підключення та повторних спроб через `POST /api/v1/devices/{device_id}/events` і параметри `retry_delay_seconds`.


## Analytics and LLM delay explanations

| Method | Endpoint | Description |
|---|---|---|
| POST | `/api/v1/analytics/delay-explanations` | Analyze delivery delay evidence using the configured LLM |
| GET | `/api/v1/analytics/delay-explanations` | List saved LLM analyses |
| GET | `/api/v1/analytics/delay-explanations/{analysis_id}` | Retrieve a saved LLM analysis |

See [LLM_ANALYSIS.md](LLM_ANALYSIS.md) for request/response details, provider configuration,
evidence selection, persistence, and failure behavior.
