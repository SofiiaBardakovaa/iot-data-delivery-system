#include "telemetry_record.h"

#include <ArduinoJson.h>

#include <cstdio>

#include "device_config.h"
#include "iso_time.h"
#include "sensor_validation.h"

namespace iot {

std::string encodeRecord(const TelemetryRecord& r) {
    JsonDocument doc;
    doc["v"] = kRecordFormatVersion;
    doc["uid"] = r.messageUid;
    doc["t"] = roundTo(r.temperature, 2);
    doc["l"] = roundTo(r.lightLevel, 2);
    doc["p"] = r.priority;
    doc["ts"] = static_cast<long long>(r.collectedAtEpoch);
    doc["boot"] = r.bootId;
    doc["up"] = r.uptimeSec;
    doc["att"] = r.failedAttempts;
    doc["rd"] = r.lastRetryDelayMs;
    std::string out;
    serializeJson(doc, out);
    return out;
}

bool decodeRecord(const std::string& json, TelemetryRecord& out, std::string& error) {
    JsonDocument doc;
    const DeserializationError err = deserializeJson(doc, json);
    if (err) {
        error = std::string("json: ") + err.c_str();
        return false;
    }
    if (!doc["v"].is<int>() || doc["v"].as<int>() != kRecordFormatVersion) {
        error = "unsupported record version";
        return false;
    }
    if (!doc["uid"].is<const char*>() || !doc["t"].is<double>() || !doc["l"].is<double>() ||
        !doc["ts"].is<long long>() || !doc["boot"].is<uint32_t>() || !doc["up"].is<uint32_t>()) {
        error = "missing mandatory field";
        return false;
    }

    TelemetryRecord r;
    r.messageUid = doc["uid"].as<const char*>();
    r.temperature = doc["t"].as<double>();
    r.lightLevel = doc["l"].as<double>();
    r.priority = doc["p"] | "normal";
    r.collectedAtEpoch = doc["ts"].as<long long>();
    r.bootId = doc["boot"].as<uint32_t>();
    r.uptimeSec = doc["up"].as<uint32_t>();
    r.failedAttempts = doc["att"] | 0u;
    r.lastRetryDelayMs = doc["rd"] | 0u;

    if (!isValidMessageUid(r.messageUid)) {
        error = "invalid message_uid";
        return false;
    }
    if (r.collectedAtEpoch != 0 && !isPlausibleEpoch(r.collectedAtEpoch)) {
        error = "implausible timestamp";
        return false;
    }
    out = r;
    return true;
}

std::string buildMessageUid(const std::string& deviceUid, uint32_t installId, uint32_t bootId, uint32_t sequence) {
    char suffix[40];
    std::snprintf(suffix, sizeof(suffix), "-%08lx-%lu-%lu", static_cast<unsigned long>(installId),
                  static_cast<unsigned long>(bootId), static_cast<unsigned long>(sequence));
    return deviceUid + suffix;
}

bool isValidMessageUid(const std::string& uid) {
    return isValidIdentifier(uid, 3, 128, "._:-");
}

std::string buildTelemetryPayload(const TelemetryRecord& r, const std::string& deviceUid, const char* source) {
    JsonDocument doc;
    doc["message_uid"] = r.messageUid;
    doc["device_uid"] = deviceUid;
    doc["temperature"] = roundTo(r.temperature, 2);
    doc["light_level"] = roundTo(r.lightLevel, 2);
    doc["priority"] = r.priority;
    doc["source"] = source;
    doc["collected_at"] = formatIso8601Utc(r.collectedAtEpoch);

    // Optional delivery metadata understood by the backend (TelemetryCreate):
    // attempt_number (1..1000) and retry_delay_seconds (0..86400).
    uint32_t attempt = r.failedAttempts + 1;
    if (attempt > 1000) {
        attempt = 1000;
    }
    doc["attempt_number"] = attempt;
    if (r.failedAttempts > 0) {
        double delay = r.lastRetryDelayMs / 1000.0;
        if (delay > 86400.0) {
            delay = 86400.0;
        }
        doc["retry_delay_seconds"] = roundTo(delay, 3);
    }

    std::string out;
    serializeJson(doc, out);
    return out;
}

std::string buildLoginPayload(const std::string& username, const std::string& password) {
    JsonDocument doc;
    doc["username"] = username;
    doc["password"] = password;
    std::string out;
    serializeJson(doc, out);
    return out;
}

std::string buildAckPayload(const std::string& note) {
    JsonDocument doc;
    doc["note"] = note.substr(0, 500);
    std::string out;
    serializeJson(doc, out);
    return out;
}

std::string buildEventPayload(const std::string& eventType, int64_t occurredAtEpoch, const std::string& description,
                              const std::vector<std::pair<std::string, long>>& metadata) {
    JsonDocument doc;
    doc["event_type"] = eventType;
    doc["occurred_at"] = formatIso8601Utc(occurredAtEpoch);
    if (!description.empty()) {
        doc["description"] = description.substr(0, 1000);
    }
    if (!metadata.empty()) {
        JsonObject meta = doc["metadata"].to<JsonObject>();
        for (const auto& item : metadata) {
            meta[item.first] = item.second;
        }
    }
    std::string out;
    serializeJson(doc, out);
    return out;
}

bool parseSubmitResponse(const std::string& body, SubmitResponse& out) {
    JsonDocument doc;
    if (deserializeJson(doc, body)) {
        return false;
    }
    if (!doc["status"].is<const char*>() || !doc["is_duplicate"].is<bool>() ||
        !doc["telemetry"]["id"].is<const char*>()) {
        return false;
    }
    out.status = doc["status"].as<const char*>();
    out.isDuplicate = doc["is_duplicate"].as<bool>();
    out.telemetryId = doc["telemetry"]["id"].as<const char*>();
    out.deliveryStatus = doc["telemetry"]["delivery_status"] | "";
    return true;
}

bool parseLoginResponse(const std::string& body, LoginResponse& out) {
    JsonDocument doc;
    if (deserializeJson(doc, body)) {
        return false;
    }
    if (!doc["access_token"].is<const char*>() || !doc["expires_in"].is<uint32_t>()) {
        return false;
    }
    out.accessToken = doc["access_token"].as<const char*>();
    out.expiresInSec = doc["expires_in"].as<uint32_t>();
    out.role = doc["user"]["role"] | "";
    out.deviceId = doc["user"]["device_id"] | "";
    return !out.accessToken.empty();
}

std::string parseErrorMessage(const std::string& body) {
    JsonDocument doc;
    if (deserializeJson(doc, body)) {
        return body.substr(0, 160);
    }
    const char* message = doc["error"]["message"] | static_cast<const char*>(nullptr);
    if (message != nullptr) {
        return message;
    }
    const char* detail = doc["detail"] | static_cast<const char*>(nullptr);
    return detail != nullptr ? std::string(detail) : body.substr(0, 160);
}

}  // namespace iot
