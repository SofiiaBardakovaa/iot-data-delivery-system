#include "sensor_manager.h"

#include <Wire.h>

#include "config.h"

namespace {
constexpr uint32_t kBhReinitIntervalMs = 30000;
}

SensorManager::SensorManager() : dht_(pins::kDhtData, DHT22), lightMeter_(kBh1750Address) {}

bool SensorManager::begin() {
    // DHT22 three-pin modules usually carry a 10 kOhm pull-up on DATA. The
    // internal pull-up is enabled by the library as an extra safeguard only.
    dht_.begin();

    // Custom I2C pins: Wire.begin(SDA, SCL). The ESP32 defaults (21/22) are NOT used,
    // GPIO21 is occupied by the DHT22.
    Wire.begin(pins::kI2cSda, pins::kI2cScl);

    Serial.println("[I2C] Scanning bus...");

    uint8_t foundDevices = 0;

    for (uint8_t address = 1; address < 127; ++address) {
        Serial.printf("[I2C] Checking 0x%02X... ", address);

        Wire.beginTransmission(address);
        uint8_t error = Wire.endTransmission();

        if (error == 0) {
            Serial.printf("FOUND at 0x%02X\n", address);
            ++foundDevices;
        } else {
            Serial.println("no response");
        }
    }

    Serial.printf("[I2C] Scan complete. Devices found: %u\n", foundDevices);
    const bool bhOk = initBh1750();

    Serial.printf("[SENSOR] DHT22 on GPIO%u initialized (first reading after ~2 s)\n", pins::kDhtData);
    Serial.printf("[SENSOR] BH1750 at 0x%02X (SDA=GPIO%u, SCL=GPIO%u): %s\n", kBh1750Address, pins::kI2cSda,
                  pins::kI2cScl, bhOk ? "OK" : "NOT RESPONDING");
    return bhOk;
}

bool SensorManager::initBh1750() {
    lastBhInitAttemptMs_ = millis();
    bhReady_ = lightMeter_.begin(BH1750::CONTINUOUS_HIGH_RES_MODE, kBh1750Address, &Wire);
    return bhReady_;
}

SensorSample SensorManager::read() {
    SensorSample sample;
    ++stats_.samples;

    // --- Temperature (DHT22) ---
    float temperature = dht_.readTemperature();  // NAN on timeout / checksum error
    dhtResponding_ = !isnan(temperature);
    if (fault_ == SensorFault::Temperature || fault_ == SensorFault::Both) {
        temperature = NAN;  // simulated failure, identical to a real DHT22 error
    }
    sample.temperatureC = temperature;
    sample.temperatureStatus = iot::validateTemperature(true, temperature, limits_);

    // --- Light (BH1750) ---
    if (!bhReady_ && millis() - lastBhInitAttemptMs_ >= kBhReinitIntervalMs) {
        // Sensor was not found at boot (loose wire?): try again periodically.
        if (initBh1750()) {
            Serial.println("[SENSOR] BH1750 re-initialized successfully");
        }
    }
    float lux = NAN;
    bool bhResponded = bhReady_;
    if (bhReady_) {
        lux = lightMeter_.readLightLevel();  // negative value = I2C error / not configured
        if (lux < 0) {
            bhResponded = false;
            bhReady_ = false;  // force re-initialization later
        }
    }
    if (fault_ == SensorFault::Light || fault_ == SensorFault::Both) {
        bhResponded = false;
        lux = NAN;
    }
    sample.lightLux = lux;
    sample.lightStatus = iot::validateLight(bhResponded, lux, limits_);

    if (sample.temperatureStatus != iot::ReadingStatus::Ok) {
        ++stats_.temperatureErrors;
    }
    if (sample.lightStatus != iot::ReadingStatus::Ok) {
        ++stats_.lightErrors;
    }
    // The backend requires BOTH values (TelemetryCreate.temperature and
    // light_level are mandatory), so a measurement is valid only if both are.
    sample.valid = sample.temperatureStatus == iot::ReadingStatus::Ok && sample.lightStatus == iot::ReadingStatus::Ok;
    if (sample.valid) {
        ++stats_.validSamples;
    }
    return sample;
}
