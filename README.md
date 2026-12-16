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
