# Конфігурація IoT-клієнта

## 1. Рівні конфігурації

| Рівень | Де | Що містить |
|---|---|---|
| Апаратні константи | `include/config.h` | піни, адреса BH1750, тайм-аути Wi-Fi/NTP, пауза при блокуванні |
| Секрети (заводські значення) | `include/secrets.h` (у `.gitignore`), шаблон `secrets.example.h` | Wi-Fi, URL бекенду, `device_uid`, DEVICE-акаунт, кореневий сертифікат |
| Робоча конфігурація | NVS, простір `iotcfg` | усі параметри нижче; змінюється з консолі без перепрошивки |
| Системні ідентифікатори | NVS, простір `iotsys` | `boot_count`, `install_id` (не скидаються `config reset`) |

Порядок завантаження: заводські значення → якщо в NVS є `cfg_ver = 1`, значення з NVS. Якщо `secrets.h` відсутній, прошивка збирається, але конфігурація невалідна, доставку вимкнено, а консоль показує помилки.

## 2. Параметри

| Ключ | Типово | Обмеження | Опис |
|---|---|---|---|
| `wifi_ssid` | з `secrets.h` | 1–32 символи | мережа Wi-Fi |
| `wifi_pass` | з `secrets.h` | порожньо або 8–63 | пароль (маскується) |
| `api_url` | `http://192.168.0.10:8000/api/v1` | `http://` або `https://` | базовий URL разом з `/api/v1`; кінцеві `/` видаляються |
| `ntp_server` | `pool.ntp.org` | 1–64 | сервер часу |
| `device_uid` | `ESP32-NODE-01` | 2–64 `[A-Za-z0-9._:-]` | як у `POST /devices` |
| `device_user` | з `secrets.h` | 3–64 `[A-Za-z0-9._-]` | DEVICE-акаунт |
| `device_pass` | з `secrets.h` | 1–128 | пароль (маскується) |
| `interval_ms` | 10000 | 2000–3600000 | період вимірювань |
| `http_timeout_ms` | 5000 | 1000–30000 | тайм-аут з’єднання та відповіді |
| `retry_base_ms` | 2000 | 500–60000 | база backoff |
| `retry_max_ms` | 60000 | ≥ base, ≤ 3600000 | межа backoff |
| `max_queue` | 500 | 10–2000 | ємність черги LittleFS |
| `ack_enabled` | true | true/false | виконувати `POST /ack` перед видаленням |
| `switch_enabled` | true | true/false | false — мережа завжди «доступна» |
| `switch_online_level` | 0 | 0 (LOW) / 1 (HIGH) | рівень GPIO4, що означає «мережа доступна» |

Валідація — `iot::validateConfig()` (`lib/iot_core/src/device_config.cpp`), правила для `device_uid` і `username` повторюють регулярні вирази схем бекенду.

## 3. Серійна консоль (115200 бод)

```
config show                       показати (паролі як ********)
config set interval_ms 15000      змінити в RAM
config validate                   перевірити
config save                       перевірити, записати в NVS, перепідключити Wi-Fi, скинути JWT
config discard                    відкинути незбережені зміни
config reset                      заводські значення + перезавантаження
status | queue | sensors | sync | diag switch on|off | sim sensor none|temp|light|both | reboot
```

Приклад першого налаштування без `secrets.h`:
```
config set wifi_ssid LabNet
config set wifi_pass ********
config set api_url http://192.168.0.15:8000/api/v1
config set device_uid ESP32-NODE-01
config set device_user esp32-node-01
config set device_pass ********
config save
```

## 4. Керування пристроєм

* `status` — прошивка, чип, номер завантаження, причина скидання, uptime, вільна пам’ять, стан датчиків, перемикача, Wi-Fi, годинника, LittleFS і статистика доставки.
* `reboot` — програмне перезавантаження (`ESP.restart()`); черга зберігається на флеш.
* `config reset` — очищення простору `iotcfg`, запис заводських значень, перезавантаження. Черга, `boot_count` та `install_id` не змінюються.

## 5. Безпека

* Реальні паролі не комітяться: `iot-client/.gitignore` містить `include/secrets.h`.
* NVS ESP32 не зашифрована за замовчуванням: для промислового використання слід увімкнути Flash Encryption / NVS Encryption (поза межами ЛР).
* `WiFi.persistent(false)` — облікові дані не дублюються в окремій області Wi-Fi NVS.
