// Validation of raw sensor values before they become telemetry.
#pragma once

namespace iot {

// Physical measurement ranges of the sensors (datasheets). They are
// stricter than the backend limits (temperature -50..125 C,
// light_level 0..100000 lx), so a valid reading is always accepted by the API.
struct SensorLimits {
    float temperatureMinC = -40.0f;  // DHT22 / AM2302
    float temperatureMaxC = 80.0f;
    float lightMinLux = 0.0f;  // BH1750
    float lightMaxLux = 65535.0f;
};

enum class ReadingStatus {
    Ok,
    SensorUnavailable,  // sensor not initialized / did not answer
    NotANumber,         // NaN or infinity (DHT22 checksum/timeout error)
    OutOfRange,         // outside the physical range of the sensor
};

ReadingStatus validateTemperature(bool sensorResponded, float valueC, const SensorLimits& limits);
ReadingStatus validateLight(bool sensorResponded, float valueLux, const SensorLimits& limits);

const char* readingStatusName(ReadingStatus status);

// Rounds to a fixed number of decimals so that JSON contains e.g. 23.4
// instead of 23.399999618530273.
double roundTo(double value, int decimals);

}  // namespace iot
