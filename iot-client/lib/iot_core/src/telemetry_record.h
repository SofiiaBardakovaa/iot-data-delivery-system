// Telemetry record kept in the local Store-and-Forward queue, and the JSON
// formats exchanged with the backend (see docs/lab4/API_INTEGRATION.md).
#pragma once

#include <cstdint>
#include <string>
#include <utility>
#include <vector>

namespace iot {

constexpr int kRecordFormatVersion = 1;

struct TelemetryRecord {
    // Generated ONCE when the measurement is taken and never changed on
    // retries: the backend deduplicates by this value (globally unique).
    std::string messageUid;
    double temperature = 0.0;  // degrees Celsius
    double lightLevel = 0.0;   // lux
    std::string priority = "normal";  // low | normal | high | critical

    // Collection time. 0 = the clock was not yet synchronized by NTP when
    // the measurement was taken; it is then resolved later from bootId/uptimeSec.
    int64_t collectedAtEpoch = 0;
    uint32_t bootId = 0;     // boot counter at collection time
    uint32_t uptimeSec = 0;  // seconds since boot at collection time

    // Delivery bookkeeping (persisted so it survives restarts).
    uint32_t failedAttempts = 0;
    uint32_t lastRetryDelayMs = 0;
};

// ---- Local storage format -------------------------------------------------
std::string encodeRecord(const TelemetryRecord& record);
// Returns false (with a reason) for corrupted, truncated or incomplete data.
bool decodeRecord(const std::string& json, TelemetryRecord& out, std::string& error);

// ---- Message identifiers ----------------------------------------------------
// Format: <device_uid>-<install_id:8 hex>-<boot>-<seq>, e.g. "ESP32-NODE-01-1a2b3c4d-12-37".
// install_id is random and regenerated only after a full flash erase, which
// prevents collisions with UIDs the backend already stored before the erase.
std::string buildMessageUid(const std::string& deviceUid, uint32_t installId, uint32_t bootId, uint32_t sequence);
// Same constraints as TelemetryCreate.message_uid: 3..128 chars of [A-Za-z0-9._:-].
bool isValidMessageUid(const std::string& uid);

// ---- Backend request bodies -------------------------------------------------
// Body for POST /api/v1/telemetry (TelemetryCreate). Requires collectedAtEpoch != 0.
// `source` is "esp32_direct" for Wi-Fi delivery or "android_sync" for the BLE Data Mule.
std::string buildTelemetryPayload(const TelemetryRecord& record, const std::string& deviceUid,
                                  const char* source = "esp32_direct");
// Body for POST /api/v1/auth/login (LoginRequest).
std::string buildLoginPayload(const std::string& username, const std::string& password);
// Body for POST /api/v1/telemetry/{id}/ack (TelemetryAckRequest).
std::string buildAckPayload(const std::string& note);
// Body for POST /api/v1/devices/{id}/events (ConnectionEventCreate).
std::string buildEventPayload(const std::string& eventType, int64_t occurredAtEpoch, const std::string& description,
                              const std::vector<std::pair<std::string, long>>& metadata);

// ---- Backend responses ------------------------------------------------------
struct SubmitResponse {
    std::string status;       // "accepted" | "duplicate"
    bool isDuplicate = false;
    std::string telemetryId;  // server UUID, needed for the ACK call
    std::string deliveryStatus;
};
// TelemetryIngestionResult. Returns false if mandatory fields are missing.
bool parseSubmitResponse(const std::string& body, SubmitResponse& out);

struct LoginResponse {
    std::string accessToken;
    uint32_t expiresInSec = 0;
    std::string role;
    std::string deviceId;  // UUID of the bound device (user.device_id)
};
// TokenResponse. Returns false if mandatory fields are missing.
bool parseLoginResponse(const std::string& body, LoginResponse& out);

// Extracts error.message from the backend error envelope {"error":{"code","message"}}.
std::string parseErrorMessage(const std::string& body);

}  // namespace iot
