# Документація з тестування

## 1. Підхід та ізоляція тестового середовища

Автоматизовані тести реалізовані за допомогою **Pytest** та **FastAPI TestClient**.  
У `tests/conftest.py` кожен тестовий запуск використовує ізольовану базу даних:
- за замовчуванням — тимчасову базу SQLite (`tmp_path / "test_iot_delivery.db"`) із примусовим увімкненням зовнішніх ключів (`PRAGMA foreign_keys=ON`);
- за потреби запуску проти окремої тестової БД PostgreSQL достатньо задати змінну середовища `TEST_DATABASE_URL` (робоча БД розробки ніколи не змінюється).

---

## 2. Тестові сценарії

### 2.1 Тести бази даних та міграцій (`tests/test_database.py`)
1. `test_create_device_success` — перевірка створення пристрою, генерації UUID та значень за замовчуванням.
2. `test_create_telemetry_and_relationships` — перевірка зв’язків `Device → TelemetryMessage`, `SynchronizationSession → TelemetryMessage`, `TelemetryMessage → DeliveryAttempt` і збереження окремих `collected_at` та `received_at`.
3. `test_foreign_key_rejects_unknown_device` — перевірка відхилення телеметрії для неіснуючого `device_id` (`IntegrityError`).
4. `test_unique_message_uid_constraint` — перевірка унікальності `message_uid` на рівні БД (`IntegrityError`).
5. `test_invalid_sensor_and_status_rejected_by_check_constraints` — перевірка `CHECK`-обмежень на температуру, освітленість і статуси доставки.
6. `test_delivery_attempt_and_connection_event_creation` — перевірка створення спроб доставки й подій з’єднання з JSON-метаданими.
7. `test_alembic_upgrade_and_downgrade` — перевірка застосування міграції `alembic upgrade head` та відкату `alembic downgrade base`.

### 2.2 Тести REST API (`tests/test_api.py`)
1. `test_device_crud_and_soft_deactivation` — реєстрація (201), конфлікт дубліката `device_uid` (409), читання (200), список (200), оновлення (200), м’яка деактивація (204) і недоступність деактивованого пристрою (404).
2. `test_telemetry_submission_duplicate_and_ack` — первинне приймання (201), придушення повторного `message_uid` (200, `is_duplicate=true`), ACK (200) та перевірка журналу спроб (`accepted → duplicate → acknowledged`).
3. `test_unknown_device_and_validation_errors` — невідомий пристрій (404), некоректні сенсорні показники/пріоритет/таймштамп без часового поясу (422), невалідний UUID (422).
4. `test_batch_submission_handles_mixed_outcomes` — відхилення порожнього пакета (422) та безпечна ізольована обробка змішаного пакета (accepted + duplicate + rejected).
5. `test_telemetry_filtering_and_connection_events` — фільтрація за `priority`, `delivery_status`, `collected_from` і вплив події `disconnected` на статус пристрою (`offline`).
6. `test_android_sync_session_and_dashboard_stats` — повний цикл Android-синхронізації (створення сесії, пакетне завантаження, повторне завантаження без дублікатів, завершення сесії) та перевірка агрегованих показників дашборду.

### 2.3 Наскрізний інтеграційний тест (`tests/test_integration.py`)
`test_full_iot_delivery_workflow` перевіряє повний сценарій:
1. Реєстрація ESP32-вузла та запис подій `disconnected` / `connected`.
2. Надсилання телеметрії та перевірка збереження запису в БД.
3. Повторне надсилання того ж `message_uid` — підтвердження відсутності дубліката в таблиці `telemetry_messages`.
4. Підтвердження (`ACK`) повідомлення й перевірка переходу статусу в `acknowledged`.
5. Отримання історії телеметрії пристрою та статистики доставки.
6. Перевірка реальних метрик у `/api/v1/dashboard/overview`, `/queues` та `/statistics`.

---

## 3. Команда запуску тестів

```powershell
.\.venv\Scripts\pytest.exe -v
```

Запуск проти окремої тестової БД PostgreSQL:
```powershell
$env:TEST_DATABASE_URL="postgresql+psycopg://iot_user:iot_password@localhost:5432/iot_delivery_test"
.\.venv\Scripts\pytest.exe -v
```

---

## 4. Результати виконання

Після фінального запуску тестів отримано результат:
- **Всього тестів:** 14
- **Пройдено успішно:** 14 (`100%`)
- **Помилок / пропущених:** 0
