# Програмна система контролю доставки IoT-даних через канали з переривчастим зв’язком (Backend & Database)

Серверна частина лабораторної роботи №2 для прототипу Store-and-Forward / Delay-Tolerant Networking (DTN) системи моніторингу IoT-телеметрії на базі **FastAPI**, **PostgreSQL 16**, **SQLAlchemy 2.0**, **Alembic** та **Pydantic v2**.

## Основні можливості

- Реєстрація та управління вузлами ESP32 (`device_uid`, статуси, м’яка деактивація зі збереженням історії).
- Приймання телеметричних повідомлень (температура, освітленість, пріоритет, канал надходження) в одиночному та пакетному режимах.
- Ідемпотентна дедуплікація за `message_uid` для прямих повторних спроб ESP32 і мобільної синхронізації через Android (BLE Data Mule).
- Роздільне збереження `collected_at` (час збору на пристрої) і `received_at` (час отримання сервером).
- Підтвердження приймання (`ACK`) і трасування всіх спроб доставки (`delivery_attempts`).
- Журнал подій з’єднання (`connection_events`) та сесій Android-синхронізації (`synchronization_sessions`).
- Агреговані показники, черги за пріоритетами та статистика затримок для вебпанелі моніторингу.
- Повна специфікація OpenAPI (Swagger UI `/docs` та ReDoc `/redoc`).

## Структура проєкту

- `app/` — вихідний код сервера (`core`, `models`, `schemas`, `repositories`, `services`, `api/v1`, `main.py`)
- `alembic/` — конфігурація та міграції БД
- `tests/` — тести БД, REST API та наскрізний інтеграційний тест
- `docs/` — документація українською мовою та діаграми (`ARCHITECTURE.md`, `DATABASE_DESIGN.md`, `API_SPECIFICATION.md`, `TESTING.md`, `diagrams/`)
- `Dockerfile`, `docker-compose.yml` — контейнеризація FastAPI + PostgreSQL 16
- `.env.example` — шаблон змінних середовища

## Локальний запуск через Docker Compose (рекомендовано для PostgreSQL)

1. Скопіюйте файл конфігурації:
   ```powershell
   Copy-Item .env.example .env
   ```
2. Запустіть PostgreSQL та API (міграції `alembic upgrade head` застосуються автоматично):
   ```powershell
   docker-compose up --build
   ```
3. Відкрийте у браузері:
   - Swagger UI: http://localhost:8000/docs
   - ReDoc: http://localhost:8000/redoc
   - Healthcheck: http://localhost:8000/health

## Локальний запуск у віртуальному середовищі Python

1. Створіть та активуйте середовище:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
2. Налаштуйте `.env` (вкажіть актуальний `DATABASE_URL`, наприклад PostgreSQL або SQLite для локального прототипування).
3. Застосуйте міграції бази даних:
   ```powershell
   .\.venv\Scripts\alembic.exe upgrade head
   ```
4. Запустіть сервер розробки:
   ```powershell
   .\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload
   ```

## Запуск тестів

```powershell
.\.venv\Scripts\pytest.exe -v
```


## Адміністрування та автентифікація (ЛР3)

Для адміністративних операцій використовується JWT Bearer-автентифікація та RBAC.
Перший обліковий запис адміністратора створюється локальною командою, а не відкритим
публічним endpoint:

```powershell
python -m scripts.create_admin
```

Після створення адміністратора увійдіть через `POST /api/v1/auth/login` і передавайте
отриманий `access_token` у заголовку `Authorization: Bearer <token>`.

Основні адміністративні маршрути:

- `GET/POST /api/v1/admin/users` — перегляд і створення облікових записів;
- `GET/PATCH /api/v1/admin/users/{user_id}` — перегляд і редагування профілю;
- `PATCH /api/v1/admin/users/{user_id}/role` — призначення ролі;
- `PATCH /api/v1/admin/users/{user_id}/status` — блокування/активація облікового запису;
- `GET /api/v1/admin/devices` та `PATCH /api/v1/admin/devices/{device_id}/status` — адміністрування вузлів;
- `GET/PATCH /api/v1/admin/settings` — перегляд і зміна дозволених системних параметрів;
- `GET /api/v1/admin/audit-logs` — пошук журналу адміністративних дій;
- `GET /api/v1/auth/me` — дані поточного користувача без хешу пароля.

Роль `ADMIN` має повний доступ до адміністративних операцій; `OPERATOR` може керувати
операційними статусами пристроїв у дозволених межах; `VIEWER` не має доступу до
адміністративних маршрутів; `DEVICE` призначена технічній ідентичності вузла.
Останнього активного адміністратора не можна понизити в ролі, заблокувати або деактивувати.
Секрети та паролі не повертаються API й не зберігаються у відкритому вигляді.

Для тестування в SQLite можна задати `DATABASE_URL=sqlite:///./test.db`; у штатному
розгортанні використовується PostgreSQL 16. Залежності проєкту встановлюються командою
`pip install -r requirements.txt` (зокрема `psycopg` та `bcrypt`).


## LLM delay explanations

The backend exposes an OpenAI-compatible LLM integration:

- `POST /api/v1/analytics/delay-explanations` — analyze one device and a time window.
- `GET /api/v1/analytics/delay-explanations` — list saved analyses.
- `GET /api/v1/analytics/delay-explanations/{analysis_id}` — retrieve one saved result.

Configure these variables in `.env` (see `.env.example`):

```env
LLM_PROVIDER_URL=http://host.docker.internal:11434/v1/chat/completions
LLM_MODEL_NAME=your-local-model
LLM_API_KEY=
LLM_TIMEOUT_SECONDS=45
```

`LLM_PROVIDER_URL` must be the complete OpenAI-compatible Chat Completions URL. For a local Ollama
instance running on the host while the API runs in Docker, `host.docker.internal` is usually the
appropriate hostname. A hosted provider may require an API key. Do not commit `.env` or API keys.

The endpoint builds its analysis context from persisted connection events, telemetry records,
delivery attempts and synchronization sessions. It stores the result in `llm_analyses`. The LLM
cannot mutate telemetry or delivery state. If no provider is configured or the provider fails,
the analysis is stored with status `failed`; telemetry ingestion and synchronization remain
available.

After changing the database schema, apply migrations:

```bash
docker compose exec api alembic upgrade head
```

For local development, create `.env` from `.env.example` and configure `DATABASE_URL`.
