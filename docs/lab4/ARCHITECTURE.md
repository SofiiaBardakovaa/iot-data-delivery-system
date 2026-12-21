# Архітектура програмного забезпечення IoT-клієнта

Діаграма компонентів: [diagrams/architecture.mmd](diagrams/architecture.mmd) ([PNG](diagrams/architecture.png)).

## 1. Загальна структура

```
iot-client/
├── platformio.ini            середовища esp32dev (прошивка) і native (unit-тести)
├── include/                  заголовки модулів прошивки, config.h, secrets.example.h
├── src/                      реалізація модулів прошивки (Arduino-ESP32)
├── lib/iot_core/src/         платформонезалежна бізнес-логіка (чистий C++17)
├── test/                     Unity-тести для lib/iot_core + JSON-фікстура контракту
└── tools/provision_device.py реєстрація пристрою та DEVICE-акаунта через REST API
```

Ключове архітектурне рішення — **розділення на два шари**:

1. `lib/iot_core` — логіка, яка не залежить від Arduino: черга Store-and-Forward, формат запису, JSON-запити і розбір відповідей, класифікація HTTP-відповідей, backoff, валідація конфігурації та вимірювань, обробка перемикача. Доступ до файлової системи — через інтерфейс `IFileStore`. Цей шар компілюється і для ESP32, і для ПК, тому покривається автоматичними тестами.
2. `src/` — адаптери апаратури та мережі: LittleFS, NVS, Wi-Fi, HTTPClient, датчики, серійна консоль.

## 2. Модулі та їх відповідальність

| Модуль | Файли | Відповідальність |
|---|---|---|
| **SensorManager** | `sensor_manager.*` | Ініціалізація DHT22 і BH1750 (I2C на GPIO17/16), читання, валідація, повторна ініціалізація BH1750, імітація збоїв (`sim sensor`) |
| **StorageManager** | `storage_manager.*` | Монтування LittleFS, `LittleFsStore` (атомарний запис), доступ до `MessageQueue` |
| **MessageQueue** | `lib/iot_core/message_queue.*` | Персистентна FIFO-черга: `/q` (очікують), `/bad` (пошкоджені), `/rej` (відхилені); відновлення після перезавантаження |
| **NetworkManager** | `network_manager.*` | Опитування GPIO4 з антибрязкотом, керування Wi-Fi (підключення/тайм-аут/повтор/вимкнення радіо), NTP, журнал подій з’єднання |
| **ApiClient** | `api_client.*` | HTTP/HTTPS POST з тайм-аутами, вхід DEVICE-акаунта, зберігання JWT і `device_id` |
| **DeliveryManager** | `delivery_manager.*` | Конвеєр Store-and-Forward: перевірка мережі і часу, автентифікація, надсилання найстарішого повідомлення, ACK, видалення лише після підтвердження, backoff + jitter, події синхронізації |
| **ConfigManager** | `config_manager.*` + `lib/iot_core/device_config.*` | Завантаження/збереження параметрів у NVS, заводські значення з `secrets.h`, валідація |
| **DeviceManager** | `device_manager.*` | Лічильник завантажень, `install_id`, причина скидання, діагностика (heap, uptime), перезавантаження |
| **SerialConsole** | `serial_console.*` | Команди `status`, `config …`, `queue`, `sync`, `diag switch`, `sim sensor`, `reboot` |
| **main.cpp** | `main.cpp` | Ініціалізація модулів і неблокувальний головний цикл |

## 3. Взаємодія в головному циклі

```
loop():
  NetworkManager.loop()      перемикач → стан Wi-Fi → NTP
  кожні interval_ms:         SensorManager.read() → валідація → TelemetryRecord → MessageQueue.enqueue()
  DeliveryManager.loop()     ≤ 1 HTTP-обмін за ітерацію
  SerialConsole.loop()
  кожні 30 с:                рядок [STATUS]
```

Вимірювання виконуються **незалежно від стану мережі**. Доставка — окремий процес, що читає чергу; єдина точка зв’язку між ними — LittleFS. Тому перезавантаження чи втрата мережі не впливають на збережені дані.

## 4. Технології та бібліотеки

| Компонент | Версія | Призначення |
|---|---|---|
| PlatformIO Core | 6.x | збірка, прошивка, тести |
| Arduino-ESP32 | 2.0.17 (ESP-IDF 4.4) | WiFi, HTTPClient, LittleFS, Preferences |
| ArduinoJson | 7.x | серіалізація JSON (і на ESP32, і в тестах) |
| Adafruit DHT sensor library | 1.4.x | DHT22 |
| claws/BH1750 | 1.3.x | BH1750 |
| Unity | вбудований у PlatformIO | unit-тести |

## 5. Принципи проєктування

* **Store-and-Forward:** кожне валідне вимірювання спочатку записується на флеш і лише потім надсилається.
* **Ідемпотентність:** `message_uid` генерується один раз і зберігається разом із записом; повтори безпечні завдяки дедуплікації на сервері.
* **Нічого не видаляється мовчки:** видалення — лише після підтвердження; проблемні записи переносяться в `/bad` чи `/rej`.
* **Неблокувальність:** жодних довгих `delay()`; тривалість HTTP обмежена `http_timeout_ms`.
* **Безпека конфігурації:** секрети не потрапляють у Git (`secrets.h` у `.gitignore`), паролі маскуються в консолі; HTTPS вимагає кореневого сертифіката (вимкнення перевірки — лише явним прапорцем збірки).
