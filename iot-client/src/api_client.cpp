#include "api_client.h"

#include <HTTPClient.h>
#include <WiFiClient.h>
#include <WiFiClientSecure.h>

#include "config.h"

void ApiClient::begin(const iot::DeviceConfig* config, const char* rootCa) {
    config_ = config;
    rootCa_ = rootCa;
}

bool ApiClient::hasValidToken() const {
    if (token_.empty()) {
        return false;
    }
    // Refresh shortly before the JWT "exp" to avoid a guaranteed 401.
    const uint32_t margin = timing::kTokenRefreshMarginSec * 1000UL;
    const uint32_t usable = tokenLifetimeMs_ > margin ? tokenLifetimeMs_ - margin : tokenLifetimeMs_ / 2;
    return millis() - tokenObtainedMs_ < usable;
}

HttpResult ApiClient::postJson(const std::string& path, const std::string& body, bool withAuth) {
    HttpResult result;
    const std::string url = config_->apiBaseUrl + path;
    const bool https = url.rfind("https://", 0) == 0;

    WiFiClient plainClient;
    WiFiClientSecure secureClient;
    HTTPClient http;
    http.setConnectTimeout(static_cast<int32_t>(config_->httpTimeoutMs));
    http.setTimeout(static_cast<uint16_t>(config_->httpTimeoutMs));
    http.setReuse(false);

    bool started = false;
    if (https) {
        if (rootCa_ != nullptr) {
            secureClient.setCACert(rootCa_);
        } else {
#ifdef IOT_ALLOW_INSECURE_TLS
            secureClient.setInsecure();  // explicit opt-in build flag only (lab testing)
#else
            result.code = -100;
            result.body = "https:// requires SECRET_BACKEND_ROOT_CA (or build flag IOT_ALLOW_INSECURE_TLS)";
            return result;
#endif
        }
        started = http.begin(secureClient, url.c_str());
    } else {
        started = http.begin(plainClient, url.c_str());
    }
    if (!started) {
        result.code = -101;
        result.body = "invalid URL";
        return result;
    }

    http.addHeader("Content-Type", "application/json");
    http.addHeader("Accept", "application/json");
    if (withAuth && !token_.empty()) {
        http.addHeader("Authorization", String("Bearer ") + token_.c_str());
    }

    const uint32_t started_ms = millis();
    result.code = http.POST(reinterpret_cast<uint8_t*>(const_cast<char*>(body.data())), body.size());
    result.durationMs = millis() - started_ms;
    result.body = result.code > 0 ? http.getString() : HTTPClient::errorToString(result.code);
    http.end();
    return result;
}

HttpResult ApiClient::login() {
    token_.clear();
    HttpResult result =
        postJson("/auth/login", iot::buildLoginPayload(config_->deviceUsername, config_->devicePassword), false);
    if (result.code != 200) {
        // The caller prints this text. A server or proxy may quote the request, so the password is
        // removed before the message is extracted (raw text) and after it (decoded JSON).
        const std::string message = iot::parseErrorMessage(iot::redactSecrets(result.body.c_str(), *config_));
        result.body = iot::redactSecrets(message, *config_).c_str();
        return result;
    }
    iot::LoginResponse login;
    if (!iot::parseLoginResponse(result.body.c_str(), login)) {
        HttpResult bad = result;
        bad.code = -102;
        bad.body = "unexpected login response format";  // the original body may contain a token
        return bad;
    }
    if (login.role != "device") {
        Serial.printf("[API] WARNING: account role is '%s', expected 'device'\n", login.role.c_str());
    }
    token_ = login.accessToken;
    deviceId_ = login.deviceId;
    tokenObtainedMs_ = millis();
    tokenLifetimeMs_ = login.expiresInSec * 1000UL;
    return result;
}

HttpResult ApiClient::submitTelemetry(const std::string& payloadJson) {
    return postJson("/telemetry", payloadJson, true);
}

HttpResult ApiClient::acknowledge(const std::string& telemetryId, const std::string& note) {
    return postJson("/telemetry/" + telemetryId + "/ack", iot::buildAckPayload(note), true);
}

HttpResult ApiClient::postEvent(const std::string& payloadJson) {
    if (deviceId_.empty()) {
        HttpResult r;
        r.code = -103;
        r.body = "device UUID unknown (login first)";
        return r;
    }
    return postJson("/devices/" + deviceId_ + "/events", payloadJson, true);
}
