#include "sensor_validation.h"

#include <cmath>

namespace iot {

static ReadingStatus validateRange(bool responded, float value, float minV, float maxV) {
    if (!responded) {
        return ReadingStatus::SensorUnavailable;
    }
    if (std::isnan(value) || std::isinf(value)) {
        return ReadingStatus::NotANumber;
    }
    if (value < minV || value > maxV) {
        return ReadingStatus::OutOfRange;
    }
    return ReadingStatus::Ok;
}

ReadingStatus validateTemperature(bool sensorResponded, float valueC, const SensorLimits& limits) {
    return validateRange(sensorResponded, valueC, limits.temperatureMinC, limits.temperatureMaxC);
}

ReadingStatus validateLight(bool sensorResponded, float valueLux, const SensorLimits& limits) {
    return validateRange(sensorResponded, valueLux, limits.lightMinLux, limits.lightMaxLux);
}

const char* readingStatusName(ReadingStatus status) {
    switch (status) {
        case ReadingStatus::Ok: return "ok";
        case ReadingStatus::SensorUnavailable: return "sensor_unavailable";
        case ReadingStatus::NotANumber: return "not_a_number";
        case ReadingStatus::OutOfRange: return "out_of_range";
    }
    return "unknown";
}

double roundTo(double value, int decimals) {
    double factor = 1.0;
    for (int i = 0; i < decimals; ++i) {
        factor *= 10.0;
    }
    return std::round(value * factor) / factor;
}

}  // namespace iot
