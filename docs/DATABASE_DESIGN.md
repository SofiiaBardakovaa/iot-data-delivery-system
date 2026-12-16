# Проєктування бази даних (PostgreSQL 16)

## 1. Загальна структура схеми

Реляційна база даних системи контролю доставки IoT-даних складається з **5 таблиць**:
1. `devices` — зареєстровані апаратні вузли ESP32;
2. `synchronization_sessions` — сесії мобільної офлайн-синхронізації через Android (BLE Data Mule);
3. `telemetry_messages` — дискретні телеметричні повідомлення (температура та освітленість);
4. `delivery_attempts` — журнал спроб передавання й підтвердження кожного повідомлення;
5. `connection_events` — журнал подій підключення, відключення, повторних спроб та синхронізації.

Діаграми схеми:
- Концептуальна ER-діаграма (Crow's Foot): [er_diagram.mmd](file:///d:/university/3_course_1st_semester/AtRK/lab1/docs/diagrams/er_diagram.mmd), [er_diagram.svg](file:///d:/university/3_course_1st_semester/AtRK/lab1/docs/diagrams/er_diagram.svg), [er_diagram.png](file:///d:/university/3_course_1st_semester/AtRK/lab1/docs/diagrams/er_diagram.png)
- Фізична діаграма структури БД: [db_structure_diagram.puml](file:///d:/university/3_course_1st_semester/AtRK/lab1/docs/diagrams/db_structure_diagram.puml), [db_structure_diagram.svg](file:///d:/university/3_course_1st_semester/AtRK/lab1/docs/diagrams/db_structure_diagram.svg), [db_structure_diagram.png](file:///d:/university/3_course_1st_semester/AtRK/lab1/docs/diagrams/db_structure_diagram.png)

---

## 2. Опис таблиць, атрибутів, ключів та обмежень

### 2.1 Таблиця `devices`
Призначення: зберігає метадані та стан зареєстрованих IoT-вузлів.

| Стовпець | Тип (PostgreSQL) | Обмеження | Опис |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PRIMARY KEY` | Внутрішній сурогатний ключ пристрою |
| `device_uid` | `VARCHAR(64)` | `NOT NULL`, `UNIQUE`, `INDEX` | Апаратний / QR-ідентифікатор ESP32 (напр. `ESP32-NODE-01`) |
| `name` | `VARCHAR(120)` | `NOT NULL` | Назва пристрою |
| `description` | `TEXT` | `NULL` | Опис розміщення та підключених сенсорів |
| `device_type` | `VARCHAR(50)` | `NOT NULL` | Тип пристрою (за замовчуванням `esp32`) |
| `status` | `VARCHAR(20)` | `NOT NULL`, `CHECK`, `INDEX` | Статус (`active`, `inactive`, `offline`, `maintenance`, `deactivated`) |
| `is_deleted` | `BOOLEAN` | `NOT NULL` | Прапорець м’якої деактивації для збереження історії |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL` | Час реєстрації |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL` | Час останнього оновлення |
| `last_seen_at` | `TIMESTAMPTZ` | `NULL` | Час останньої активності пристрою |

### 2.2 Таблиця `synchronization_sessions`
Призначення: відстежує передавання буферизованих повідомлень від ESP32 через Android-застосунок до сервера.

| Стовпець | Тип (PostgreSQL) | Обмеження | Опис |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PRIMARY KEY` | Ідентифікатор сесії |
| `device_id` | `UUID` | `NOT NULL`, `FK -> devices.id (RESTRICT)`, `INDEX` | Цільовий IoT-пристрій |
| `client_identifier` | `VARCHAR(120)` | `NULL` | Ідентифікатор Android-клієнта |
| `started_at` | `TIMESTAMPTZ` | `NOT NULL` | Час початку сесії |
| `completed_at` | `TIMESTAMPTZ` | `NULL` | Час завершення сесії |
| `status` | `VARCHAR(20)` | `NOT NULL`, `CHECK`, `INDEX` | Статус (`in_progress`, `completed`, `failed`, `partial`) |
| `messages_received` | `INTEGER` | `NOT NULL`, `CHECK >= 0` | Загальна кількість оброблених повідомлень у сесії |
| `messages_synchronized` | `INTEGER` | `NOT NULL`, `CHECK >= 0` | Кількість нових збережених повідомлень |
| `messages_duplicated` | `INTEGER` | `NOT NULL`, `CHECK >= 0` | Кількість придушених дублікатів |
| `error_description` | `TEXT` | `NULL` | Опис помилки при `failed` / `partial` |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL` | Час створення запису |

### 2.3 Таблиця `telemetry_messages`
Призначення: зберігає сенсорні повідомлення (температура й освітленість) з контролем унікальності та статусу доставки.

| Стовпець | Тип (PostgreSQL) | Обмеження | Опис |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PRIMARY KEY` | Внутрішній ідентифікатор повідомлення |
| `message_uid` | `VARCHAR(128)` | `NOT NULL`, `UNIQUE`, `INDEX` | Глобально унікальний ID повідомлення від ESP32 (захист від дублікатів) |
| `device_id` | `UUID` | `NOT NULL`, `FK -> devices.id (RESTRICT)`, `INDEX` | Пристрій-джерело |
| `sync_session_id` | `UUID` | `NULL`, `FK -> synchronization_sessions.id (SET NULL)`, `INDEX` | Сесія Android-синхронізації (якщо надійшло через BLE-синхронізацію) |
| `temperature` | `DOUBLE PRECISION` | `NOT NULL`, `CHECK (-50.0..125.0)` | Температура (°C) |
| `light_level` | `DOUBLE PRECISION` | `NOT NULL`, `CHECK (0.0..100000.0)` | Рівень освітленості (lx) |
| `priority` | `VARCHAR(16)` | `NOT NULL`, `CHECK`, `INDEX` | Пріоритет (`low`, `normal`, `high`, `critical`) |
| `delivery_status` | `VARCHAR(20)` | `NOT NULL`, `CHECK`, `INDEX` | Статус (`pending`, `received`, `acknowledged`, `failed`) |
| `source` | `VARCHAR(20)` | `NOT NULL`, `CHECK` | Канал надходження (`esp32_direct`, `android_sync`) |
| `collected_at` | `TIMESTAMPTZ` | `NOT NULL`, `INDEX` | Оригінальний час збору показників на пристрої |
| `received_at` | `TIMESTAMPTZ` | `NOT NULL`, `INDEX` | Час фактичного приймання сервером |
| `acknowledged_at` | `TIMESTAMPTZ` | `NULL` | Час підтвердження (`ACK`) |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL` | Час створення запису в БД |

Додаткові складені індекси:
- `ix_telemetry_device_collected` (`device_id`, `collected_at`) — швидка вибірка історії пристрою за часовим інтервалом;
- `ix_telemetry_status_priority` (`delivery_status`, `priority`) — швидкий моніторинг черг у вебпанелі.

### 2.4 Таблиця `delivery_attempts`
Призначення: забезпечує трасованість повторних спроб передавання, дублікатів і підтвердження отримання.

| Стовпець | Тип (PostgreSQL) | Обмеження | Опис |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PRIMARY KEY` | Ідентифікатор спроби |
| `message_id` | `UUID` | `NOT NULL`, `FK -> telemetry_messages.id (RESTRICT)`, `INDEX` | Повідомлення телеметрії |
| `attempt_number` | `INTEGER` | `NOT NULL`, `CHECK >= 1` | Порядковий номер спроби (унікальний у межах `message_id`) |
| `attempted_at` | `TIMESTAMPTZ` | `NOT NULL` | Час фіксації спроби |
| `result` | `VARCHAR(20)` | `NOT NULL`, `CHECK` | Результат (`accepted`, `duplicate`, `acknowledged`, `failed`, `rejected`) |
| `error_description` | `TEXT` | `NULL` | Повідомлення про причину збою або примітка ACK |
| `retry_delay_seconds` | `DOUBLE PRECISION` | `NULL`, `CHECK >= 0.0` | Інтервал затримки перед спробою (Backoff + Jitter) |

Унікальне обмеження: `uq_delivery_attempt_message_number (message_id, attempt_number)`.

### 2.5 Таблиця `connection_events`
Призначення: журнал мережевих розривів, повторних спроб і подій синхронізації для вебпанелі та опційного LLM-аналізу.

| Стовпець | Тип (PostgreSQL) | Обмеження | Опис |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PRIMARY KEY` | Ідентифікатор події |
| `device_id` | `UUID` | `NOT NULL`, `FK -> devices.id (RESTRICT)`, `INDEX` | Пристрій |
| `event_type` | `VARCHAR(32)` | `NOT NULL`, `CHECK`, `INDEX` | Тип (`connected`, `disconnected`, `retry_started`, `synchronization_started`, `synchronization_completed`, `synchronization_failed`) |
| `occurred_at` | `TIMESTAMPTZ` | `NOT NULL`, `INDEX` | Час виникнення події на вузлі або клієнті |
| `description` | `TEXT` | `NULL` | Текстовий опис події |
| `metadata` | `JSONB` | `NULL` | Додаткові параметри (RSSI, розмір буфера в LittleFS тощо) |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL` | Час запису події |

Додатковий складений індекс: `ix_connection_events_device_occurred` (`device_id`, `occurred_at`).

---

## 3. Зв’язки та політика цілісності

- `devices` (1) → `telemetry_messages` (0..N), `ON DELETE RESTRICT`
- `devices` (1) → `connection_events` (0..N), `ON DELETE RESTRICT`
- `devices` (1) → `synchronization_sessions` (0..N), `ON DELETE RESTRICT`
- `synchronization_sessions` (0..1) → `telemetry_messages` (0..N), `ON DELETE SET NULL` (необов’язковий зв’язок для повідомлень, завантажених через Android BLE; прямі повідомлення ESP32 мають `sync_session_id = NULL`)
- `telemetry_messages` (1) → `delivery_attempts` (0..N), `ON DELETE RESTRICT`

Обґрунтування політики `ON DELETE RESTRICT` та м’якої деактивації (`devices.is_deleted`): телеметрія та спроби доставки формують аудиторну історію надійності каналу. Каскадне видалення пристрою або повідомлень зруйнувало б історію статистики та перевірку затримок; тому `DELETE /api/v1/devices/{device_id}` виконує деактивацію (`status = 'deactivated'`, `is_deleted = true`), а телеметрія захищена від видалення.

---

## 4. Нормалізація бази даних (1NF, 2NF, 3NF)

### Перша нормальна форма (1NF)
Усі таблиці схеми (`devices`, `synchronization_sessions`, `telemetry_messages`, `delivery_attempts`, `connection_events`) мають визначений первинний ключ (`id` типу `UUID`) і містять атомарні скалярні значення в кожному стовпці без повторюваних груп чи масивів фіксованих спроб усередині рядка:
- замість зберігання списку спроб доставки (`attempt_1_at`, `attempt_2_at`, ...) у таблиці `telemetry_messages`, кожна спроба винесена в окремий рядок таблиці `delivery_attempts`;
- замість вбудованого журналу розривів у таблиці `devices`, події збережено окремими рядками в `connection_events`;
- поле `connection_events.metadata` містить розширюваний контекст події (наприклад, RSSI або параметри середовища), який не бере участі в реляційних ключах чи агрегаціях схеми.

### Друга нормальна форма (2NF)
Кожна таблиця вже перебуває в 1NF та має **простий одностовпцевий первинний ключ** (`id`), а для таблиці `delivery_attempts`, що також має складений кандидатний ключ `(message_id, attempt_number)`, усі неключові атрибути (`attempted_at`, `result`, `error_description`, `retry_delay_seconds`) функціонально залежать від повної пари `(message_id, attempt_number)` (тобто конкретної спроби конкретного повідомлення), а не лише від `message_id`. Атрибути пристрою (`name`, `device_uid`) не дублюються в `telemetry_messages`, а винесені в `devices`.

### Третя нормальна форма (3NF)
У жодній таблиці немає **транзитивних функціональних залежностей** між неключовими атрибутами:
- у `telemetry_messages` не зберігаються `device_uid`, `device_name` або `client_identifier` — натомість зберігаються лише зовнішні ключі `device_id` (посилання на `devices`) та `sync_session_id` (посилання на `synchronization_sessions`);
- у `delivery_attempts` не дублюються `device_id` або `message_uid`, оскільки вони транзитивно визначаються через `message_id -> telemetry_messages`;
- у `synchronization_sessions` `device_id` посилається на `devices`, без дублювання назви чи опису вузла;
- статистика для вебінтерфейсу (загальна кількість повідомлень, середня температура, максимальна освітленість, середня затримка доставки) обчислюється динамічно SQL-агрегаціями з `telemetry_messages` та `delivery_attempts`, а не зберігається як похідний кеш у `devices`.
