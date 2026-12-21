// HTTP(S) client for the existing FastAPI backend (see docs/lab4/API_INTEGRATION.md).
#pragma once

#include <Arduino.h>

#include <string>

#include "device_config.h"
#include "telemetry_record.h"

struct HttpResult {
    int code = 0;      // HTTP status, or a negative HTTPClient error code
    String body;
    uint32_t durationMs = 0;
};

class ApiClient {
public:
    void begin(const iot::DeviceConfig* config, const char* rootCa);

    // POST /auth/login with the DEVICE account. Stores the JWT and the bound device UUID.
    HttpResult login();
    bool hasValidToken() const;
    void invalidateToken() { token_.clear(); }
    const std::string& deviceId() const { return deviceId_; }

    // POST /telemetry
    HttpResult submitTelemetry(const std::string& payloadJson);
    // POST /telemetry/{id}/ack
    HttpResult acknowledge(const std::string& telemetryId, const std::string& note);
    // POST /devices/{deviceId}/events
    HttpResult postEvent(const std::string& payloadJson);

private:
    HttpResult postJson(const std::string& path, const std::string& body, bool withAuth);

    const iot::DeviceConfig* config_ = nullptr;
    const char* rootCa_ = nullptr;
    std::string token_;
    std::string deviceId_;
    uint32_t tokenObtainedMs_ = 0;
    uint32_t tokenLifetimeMs_ = 0;
};
