#include "delivery_manager.h"

#include <esp_system.h>

#include "backoff.h"
#include "config.h"
#include "iso_time.h"

void DeliveryManager::loop() {
    // ---- 1. Network gate: no delivery attempts while the switch says "offline".
    if (!network_.isOnline()) {
        if (wasOnline_) {
            Serial.printf("[DELIVERY] Paused: network unavailable, %u message(s) kept in LittleFS\n",
                          static_cast<unsigned>(storage_.queue().size()));
            wasOnline_ = false;
        }
        return;
    }
    if (!wasOnline_) {
        wasOnline_ = true;
        // Network restored: do not wait for a backoff timer that was computed
        // while the link was down.
        nextAttemptAtMs_ = millis();
        Serial.printf("[DELIVERY] Network available, %u message(s) waiting\n",
                      static_cast<unsigned>(storage_.queue().size()));
    }

    // ---- 2. A valid clock is needed for collected_at.
    if (!network_.timeSynced()) {
        if (!waitingForTimeLogged_) {
            Serial.println("[DELIVERY] Waiting for NTP time before sending (collected_at must be real UTC)");
            waitingForTimeLogged_ = true;
        }
        return;
    }
    waitingForTimeLogged_ = false;

    iot::MessageQueue& queue = storage_.queue();
    if (queue.needsTimestampResolution()) {
        const iot::TimestampResolution r =
            queue.resolveTimestamps(device_.bootId(), DeviceManager::nowEpoch(), DeviceManager::uptimeSec());
        if (r.resolved > 0 || r.unresolvable > 0) {
            Serial.printf("[STORAGE] Timestamps reconstructed: %u, unresolvable (moved to /rej): %u\n",
                          static_cast<unsigned>(r.resolved), static_cast<unsigned>(r.unresolvable));
        }
    }

    if (waitingUntilLater()) {
        return;
    }

    // ---- 3. Authentication (DEVICE account -> JWT).
    if (!api_.hasValidToken()) {
        if (!ensureLoggedIn()) {
            return;
        }
    }

    reportConnectivityEvents();

    if (queue.empty()) {
        if (syncInProgress_) {
            syncInProgress_ = false;
            Serial.printf("[DELIVERY] Queue drained: %lu buffered message(s) delivered\n",
                          static_cast<unsigned long>(deliveredInSync_));
            reportSyncEvent("synchronization_completed", "ESP32 local buffer fully delivered",
                            static_cast<long>(deliveredInSync_));
        }
        return;
    }
    if (!syncInProgress_ && queue.size() > 1) {
        syncInProgress_ = true;
        deliveredInSync_ = 0;
        Serial.printf("[DELIVERY] Synchronizing %u buffered message(s)\n", static_cast<unsigned>(queue.size()));
        reportSyncEvent("synchronization_started", "ESP32 started sending buffered telemetry",
                        static_cast<long>(queue.size()));
    }

    deliverOldest();
}

bool DeliveryManager::ensureLoggedIn() {
    const HttpResult result = api_.login();
    stats_.lastHttpCode = result.code;
    if (result.code == 200 && api_.hasValidToken()) {
        ++stats_.logins;
        consecutiveAuthFailures_ = 0;
        Serial.printf("[API] Logged in as '%s' (device id %s)\n", config_.get().deviceUsername.c_str(),
                      api_.deviceId().empty() ? "-" : api_.deviceId().c_str());
        return true;
    }
    ++stats_.loginFailures;
    if (result.code == 401 || result.code == 403 || result.code == 422) {
        // Wrong credentials / blocked account: retrying fast would only spam the server.
        pauseForConfigurationProblem(result, "login");
    } else {
        const iot::BackoffPolicy policy{config_.get().retryBaseMs, config_.get().retryMaxMs};
        const uint32_t delayMs = iot::backoffWithJitterMs(stats_.loginFailures > 8 ? 8 : stats_.loginFailures,
                                                          policy, esp_random());
        stats_.lastError = result.body;
        Serial.printf("[API] Login failed (%d: %s), retry in %lu ms\n", result.code, result.body.c_str(),
                      static_cast<unsigned long>(delayMs));
        nextAttemptAtMs_ = millis() + delayMs;
    }
    return false;
}

void DeliveryManager::deliverOldest() {
    iot::MessageQueue& queue = storage_.queue();
    iot::TelemetryRecord record;
    uint32_t key = 0;
    if (!queue.peekOldest(record, key)) {
        return;  // only corrupted records were found; they were quarantined
    }
    if (record.collectedAtEpoch == 0) {
        // Measured before NTP sync in this boot; resolve on the next pass.
        const iot::TimestampResolution r =
            queue.resolveTimestamps(device_.bootId(), DeviceManager::nowEpoch(), DeviceManager::uptimeSec());
        (void)r;
        return;
    }

    const std::string payload = iot::buildTelemetryPayload(record, config_.get().deviceUid);
    Serial.printf("[SEND] %s (attempt %lu) -> POST /telemetry\n", record.messageUid.c_str(),
                  static_cast<unsigned long>(record.failedAttempts + 1));
    const HttpResult result = api_.submitTelemetry(payload);
    stats_.lastHttpCode = result.code;

    iot::SubmitResponse response;
    const bool bodyValid = result.code > 0 && iot::parseSubmitResponse(result.body.c_str(), response);
    const iot::SubmitOutcome outcome = iot::classifySubmitResponse(result.code, bodyValid, response.isDuplicate);

    switch (outcome) {
        case iot::SubmitOutcome::Accepted:
        case iot::SubmitOutcome::Duplicate:
            handleStoredOnServer(key, record, response, outcome);
            break;

        case iot::SubmitOutcome::AuthRequired:
            // JWT expired or revoked: same message is retried after a fresh login.
            api_.invalidateToken();
            if (++consecutiveAuthFailures_ >= 3) {
                pauseForConfigurationProblem(result, "telemetry submit (repeated 401)");
                consecutiveAuthFailures_ = 0;
            }
            Serial.println("[SEND] 401 Unauthorized -> re-login, message kept");
            break;

        case iot::SubmitOutcome::DeviceBlocked:
            pauseForConfigurationProblem(result, "telemetry submit");
            break;

        case iot::SubmitOutcome::PermanentReject:
            // The payload can never be accepted (validation error). It is moved
            // to /rej instead of being deleted, and the queue continues.
            ++stats_.rejected;
            stats_.lastError = iot::parseErrorMessage(result.body.c_str()).c_str();
            Serial.printf("[SEND] REJECTED %d %s: %s -> moved to /rej\n", result.code, record.messageUid.c_str(),
                          stats_.lastError.c_str());
            queue.reject(key);
            break;

        case iot::SubmitOutcome::Transient:
            ++stats_.transientFailures;
            stats_.lastError = result.code > 0 ? String(iot::parseErrorMessage(result.body.c_str()).c_str())
                                               : result.body;
            scheduleRetry(key, record, stats_.lastError.c_str());
            break;
    }
}

void DeliveryManager::handleStoredOnServer(uint32_t key, iot::TelemetryRecord& record,
                                           const iot::SubmitResponse& response, iot::SubmitOutcome outcome) {
    consecutiveAuthFailures_ = 0;
    if (outcome == iot::SubmitOutcome::Accepted) {
        ++stats_.accepted;
        Serial.printf("[SEND] 201 accepted %s (server id %s)\n", record.messageUid.c_str(),
                      response.telemetryId.c_str());
    } else {
        ++stats_.duplicates;
        Serial.printf("[SEND] 200 duplicate %s: already stored, no new record created\n",
                      record.messageUid.c_str());
    }

    if (config_.get().ackEnabled) {
        const HttpResult ack = api_.acknowledge(response.telemetryId, "ESP32 confirmed delivery");
        const iot::AckOutcome ackOutcome = iot::classifyAckResponse(ack.code);
        if (ackOutcome != iot::AckOutcome::Acknowledged) {
            // The record is kept: the next attempt re-POSTs it, gets
            // "duplicate" with the same server id and repeats the ACK.
            Serial.printf("[ACK] %s failed (%d, %s), message kept for retry\n", record.messageUid.c_str(), ack.code,
                          iot::ackOutcomeName(ackOutcome));
            if (ackOutcome == iot::AckOutcome::AuthRequired) {
                api_.invalidateToken();
            } else if (ackOutcome == iot::AckOutcome::DeviceBlocked) {
                pauseForConfigurationProblem(ack, "acknowledge");
            } else {
                scheduleRetry(key, record, "ack failed");
            }
            return;
        }
        ++stats_.acknowledged;
        Serial.printf("[ACK] %s acknowledged (delivery_status=acknowledged)\n", record.messageUid.c_str());
    }

    // Only now - after the backend confirmed it stores the message - the local copy is deleted.
    if (storage_.queue().remove(key)) {
        ++stats_.removed;
        ++deliveredInSync_;
        Serial.printf("[QUEUE] Removed %s from LittleFS, %u left\n", record.messageUid.c_str(),
                      static_cast<unsigned>(storage_.queue().size()));
    } else {
        // Harmless: the next pass re-sends it and receives "duplicate".
        Serial.printf("[QUEUE] WARNING: could not delete %s, it will be re-sent as duplicate\n",
                      record.messageUid.c_str());
    }
    nextAttemptAtMs_ = millis() + timing::kInterMessageGapMs;
}

void DeliveryManager::scheduleRetry(uint32_t key, iot::TelemetryRecord& record, const char* reason) {
    const iot::BackoffPolicy policy{config_.get().retryBaseMs, config_.get().retryMaxMs};
    record.failedAttempts += 1;
    const uint32_t delayMs = iot::backoffWithJitterMs(record.failedAttempts, policy, esp_random());
    record.lastRetryDelayMs = delayMs;
    // Persist the counters (same message_uid!) so they survive a reboot.
    storage_.queue().update(key, record);
    ++stats_.retriesScheduled;
    nextAttemptAtMs_ = millis() + delayMs;
    Serial.printf("[RETRY] %s failed (%s). Attempt %lu, next try in %lu ms (exp. backoff + jitter)\n",
                  record.messageUid.c_str(), reason, static_cast<unsigned long>(record.failedAttempts),
                  static_cast<unsigned long>(delayMs));
}

void DeliveryManager::pauseForConfigurationProblem(const HttpResult& result, const char* what) {
    ++stats_.blockedResponses;
    stats_.lastError = iot::parseErrorMessage(result.body.c_str()).c_str();
    nextAttemptAtMs_ = millis() + timing::kDeviceBlockedPauseMs;
    Serial.printf("[DELIVERY] %s returned %d: %s\n", what, result.code, stats_.lastError.c_str());
    Serial.printf("[DELIVERY] Check device registration / DEVICE account. Data kept, pause %lu s\n",
                  static_cast<unsigned long>(timing::kDeviceBlockedPauseMs / 1000));
}

void DeliveryManager::reportConnectivityEvents() {
    // Best effort: connectivity events are diagnostics for the dashboard and are
    // not stored on flash. Telemetry delivery never depends on them.
    ConnectivityChange change;
    uint8_t budget = 4;
    while (budget-- > 0 && network_.popChange(change)) {
        int64_t when = change.occurredAtEpoch;
        if (when == 0) {
            // Happened before NTP sync in this boot: reconstruct from uptime.
            when = DeviceManager::nowEpoch() - static_cast<int64_t>(DeviceManager::uptimeSec() - change.uptimeSec);
        }
        const std::vector<std::pair<std::string, long>> meta = {
            {"buffered_messages", static_cast<long>(storage_.queue().size())},
            {"boot_id", static_cast<long>(device_.bootId())},
        };
        const char* type = change.connected ? "connected" : "disconnected";
        const char* description = change.connected ? "ESP32 Wi-Fi connected"
                                                   : "ESP32 Wi-Fi disconnected (switch or access point)";
        const HttpResult r = api_.postEvent(iot::buildEventPayload(type, when, description, meta));
        Serial.printf("[EVENT] %s at %s -> %d\n", type, iot::formatIso8601Utc(when).c_str(), r.code);
    }
}

void DeliveryManager::reportSyncEvent(const char* type, const char* description, long count) {
    const std::vector<std::pair<std::string, long>> meta = {{"messages", count}};
    const HttpResult r = api_.postEvent(iot::buildEventPayload(type, DeviceManager::nowEpoch(), description, meta));
    Serial.printf("[EVENT] %s (%ld) -> %d\n", type, count, r.code);
}

void DeliveryManager::printStatus(Print& out) const {
    out.printf("  delivery        : accepted=%lu duplicates=%lu acked=%lu removed=%lu\n",
               static_cast<unsigned long>(stats_.accepted), static_cast<unsigned long>(stats_.duplicates),
               static_cast<unsigned long>(stats_.acknowledged), static_cast<unsigned long>(stats_.removed));
    out.printf("  failures        : transient=%lu retries=%lu blocked=%lu rejected=%lu\n",
               static_cast<unsigned long>(stats_.transientFailures),
               static_cast<unsigned long>(stats_.retriesScheduled), static_cast<unsigned long>(stats_.blockedResponses),
               static_cast<unsigned long>(stats_.rejected));
    out.printf("  auth            : logins=%lu failures=%lu token=%s\n", static_cast<unsigned long>(stats_.logins),
               static_cast<unsigned long>(stats_.loginFailures), api_.hasValidToken() ? "valid" : "none");
    out.printf("  last HTTP code  : %d %s\n", stats_.lastHttpCode, stats_.lastError.c_str());
    if (waitingUntilLater()) {
        out.printf("  next attempt in : %ld ms\n", static_cast<long>(nextAttemptAtMs_ - millis()));
    }
}
