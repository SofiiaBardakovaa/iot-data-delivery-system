# Архітектура серверної частини системи контролю доставки IoT-даних

## 1. Загальна концепція

Серверна частина програмної системи контролю доставки IoT-даних через канали з переривчастим зв’язком реалізована відповідно до документа **Vision & Scope** та принципів **Store-and-Forward / Delay-Tolerant Networking (DTN)**. Основна мета бекенду — надійно приймати телеметричні повідомлення (температура й освітленість), виконувати їх валідацію та ідемпотентну дедуплікацію за унікальним `message_uid`, фіксувати окремо час збору (`collected_at`) і час приймання (`received_at`), відстежувати історію спроб доставки, підтверджувати приймання (`ACK`) та надавати агреговані дані для вебпанелі моніторингу.

Перший реліз є лабораторним прототипом:
- імітація переривань зв’язку здійснюється на боці апаратного вузла **ESP32** за допомогою механічного/програмного перемикача Wi-Fi 2,4 ГГц (окремий серверний рушій симуляції збоїв не дублюється);
- реальна інтеграція із супутниковими мережами не виконується;
- система не гарантує миттєву доставку в реальному часі (Real-time Latency) або абсолютну відсутність втрат даних за апаратних збоїв живлення;
- основний цикл збору, буферизації, приймання та синхронізації працює **повністю автономно без обов’язкової наявності LLM-модуля**.

---

## 2. Шарувата архітектура бекенду

Сервер побудований за модульною чотирирівневою архітектурою на базі **FastAPI + SQLAlchemy 2.0 + PostgreSQL 16 + Alembic**:

```text
app/
├── main.py                    # Точка входу FastAPI, CORS, OpenAPI, /health
├── core/
│   ├── config.py              # Конфігурація середовища (Pydantic Settings)
│   ├── database.py            # SQLAlchemy Engine, SessionLocal, Base, get_db
│   ├── enums.py               # Доменні переліки (DeviceStatus, DeliveryStatus, ...)
│   └── exceptions.py          # Винятки та централізована JSON-обробка помилок
├── models/                    # ORM-моделі PostgreSQL (SQLAlchemy 2.0)
│   ├── device.py
│   ├── telemetry_message.py
│   ├── delivery_attempt.py
│   ├── connection_event.py
│   └── sync_session.py
├── schemas/                   # Pydantic v2 DTO для валідації запитів/відповідей
│   ├── common.py
│   ├── device.py
│   ├── telemetry.py
│   ├── event.py
│   ├── sync.py
│   └── dashboard.py
├── repositories/              # Ізольований CRUD- і агрегаційний шар (SQL)
│   ├── device_repo.py
│   ├── telemetry_repo.py
│   ├── event_repo.py
│   ├── sync_repo.py
│   └── dashboard_repo.py
├── services/                  # Бізнес-логіка та транзакційні сценарії
│   ├── device_service.py
│   ├── telemetry_service.py
│   ├── event_service.py
│   ├── sync_service.py
│   └── dashboard_service.py
└── api/v1/                    # HTTP-роутери REST API (/api/v1)
    ├── devices.py
    ├── telemetry.py
    ├── sync.py
    └── dashboard.py
```

### Розподіл відповідальностей
1. **HTTP / API Layer (`app/api/v1/`)** — приймає HTTP/HTTPS-запити, валідує заголовки, path/query-параметри та JSON-тіла через Pydantic-схеми, не містить SQL-запитів.
2. **Service Layer (`app/services/`)** — реалізує бізнес-правила (перевірка реєстрації та стану пристрою, ідемпотентна дедуплікація, обробка пакетів із `SAVEPOINT` для ізоляції часткових помилок, керування ACK і сесіями синхронізації, формування транзакцій).
3. **Repository Layer (`app/repositories/`)** — інкапсулює запити до PostgreSQL (фільтрація, пагінація, сортування, агрегації).
4. **ORM & Database Layer (`app/models/`, `app/core/database.py`, `alembic/`)** — описує таблиці, зовнішні ключі, `CHECK`-обмеження, індекси та версійовані міграції схеми.

---

## 3. Взаємодія компонентів системи

| Компонент | Роль у системі | Взаємодія з Backend REST API |
| :--- | :--- | :--- |
| **ESP32 IoT Node (C++ / LittleFS)** | Зчитує температуру та освітленість, генерує `message_uid`, буферизує у Flash-пам’яті під час відключення Wi-Fi, керує повторними спробами (Exponential Backoff + Jitter). | `POST /api/v1/devices`, `POST /api/v1/telemetry`, `POST /api/v1/telemetry/batch`, `POST /api/v1/telemetry/{id}/ack`, `POST /api/v1/devices/{id}/events` |
| **Android Mobile Client (Kotlin / BLE / Room)** | Сканує QR-код пристрою (`device_uid`), зчитує буферизовані повідомлення з ESP32 через BLE GATT як Data Mule, зберігає локально в Room (SQLite) та завантажує при появі Інтернету. | `POST /api/v1/sync/sessions`, `POST /api/v1/sync/sessions/{id}/messages`, `POST /api/v1/sync/sessions/{id}/complete` |
| **Web Dashboard** | Візуалізує активні та офлайн-пристрої, черги повідомлень за пріоритетами, історію телеметрії, події з’єднання та статистику. | `GET /api/v1/dashboard/overview`, `GET /api/v1/dashboard/queues`, `GET /api/v1/dashboard/statistics`, `GET /api/v1/dashboard/devices/{id}` |
| **PostgreSQL 16** | Реляційне сховище пристроїв, телеметрії, спроб доставки, подій з’єднання та сесій синхронізації. | Через SQLAlchemy ORM і міграції Alembic |
| **LLM-модуль (опційний)** | Додатковий аналітичний модуль для рекомендаційного пояснення причин затримок на основі журналів подій і статистики. | Споживає дані з `/api/v1/devices/{id}/events` та `/api/v1/dashboard/statistics`; не блокує основний потік доставки |

---

## 4. Основні потоки даних

### 4.1 Прямий потік ESP32 → Server API
1. Вузол ESP32 зчитує сенсори та формує повідомлення з унікальним `message_uid` і міткою часу `collected_at`.
2. Якщо Wi-Fi недоступний (або перемкнутий апаратний вимикач), повідомлення зберігається у LittleFS, а при відновленні зв’язку ESP32 може надіслати подію `disconnected` / `connected` до `/api/v1/devices/{id}/events`.
3. Після відновлення Wi-Fi ESP32 передає повідомлення на `POST /api/v1/telemetry` (або `POST /api/v1/telemetry/batch`) із вказанням `retry_delay_seconds`, обчисленого на вузлі за алгоритмом Exponential Backoff with Jitter.
4. Сервер перевіряє існування й активність пристрою, перевіряє наявність `message_uid`:
   - якщо повідомлення нове — створює запис у `telemetry_messages` зі статусом `received` і `received_at = now()`, додає запис у `delivery_attempts` (`accepted`), оновлює `devices.last_seen_at` і повертає `201 Created`;
   - якщо `message_uid` вже існує — дублікат **не створюється**, фіксується спроба `duplicate` у `delivery_attempts`, повертається `200 OK` з `is_duplicate: true`.
5. Після успішного опрацювання підтвердження фіксується через `POST /api/v1/telemetry/{message_id}/ack` (`delivery_status = acknowledged`, заповнюється `acknowledged_at`).

### 4.2 Офлайн-синхронізація через Android (BLE Data Mule)
1. Коли ESP32 не має доступу до Wi-Fi, мобільний застосунок ідентифікує вузол за QR-кодом (`device_uid`) і зчитує буфер через BLE.
2. Після появи Інтернету на смартфоні застосунок створює сесію: `POST /api/v1/sync/sessions`.
3. Повідомлення передаються пакетом на `POST /api/v1/sync/sessions/{session_id}/messages` із джерелом `android_sync`.
4. Кожне повідомлення проходить ту саму перевірку унікальності за `message_uid`: раніше доставлені напряму повідомлення позначаються як `duplicate` без повторного запису в `telemetry_messages`, а лічильники сесії (`messages_received`, `messages_synchronized`, `messages_duplicated`) оновлюються атомарно.
5. Застосунок завершує сесію через `POST /api/v1/sync/sessions/{session_id}/complete`.

### 4.3 Розмежування відповідальності повторних спроб (Retries)
- Сервер **не намагається** самостійно ініціювати з’єднання з офлайн-вузлом ESP32.
- Відповідальність за планування повторного надсилання непідтверджених повідомлень (Exponential Backoff with Jitter) лежить на ESP32 або Android-клієнті.
- Бекенд зберігає метадані спроб (`attempt_number`, `retry_delay_seconds`, `result`, `error_description`) для аудиту затримок і моніторингу у вебпанелі.

---

## 5. Діаграма варіантів використання (UML Use Case)

Редаговане джерело: [use_case_diagram.puml](file:///d:/university/3_course_1st_semester/AtRK/lab1/docs/diagrams/use_case_diagram.puml)  
Експортовані зображення: [use_case_diagram.svg](file:///d:/university/3_course_1st_semester/AtRK/lab1/docs/diagrams/use_case_diagram.svg), [use_case_diagram.png](file:///d:/university/3_course_1st_semester/AtRK/lab1/docs/diagrams/use_case_diagram.png)
