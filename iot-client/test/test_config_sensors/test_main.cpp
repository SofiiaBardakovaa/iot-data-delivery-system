// Host-side unit tests: configuration validation/editing, sensor validation, switch logic.
#include <unity.h>

#include <cmath>
#include <string>

#include "device_config.h"
#include "serial_command.h"
#include "telemetry_record.h"
#include "sensor_validation.h"
#include "switch_logic.h"

using namespace iot;

void setUp() {}
void tearDown() {}

static DeviceConfig validConfig() {
    DeviceConfig c;
    c.wifiSsid = "LabNet";
    c.wifiPassword = "password123";
    c.apiBaseUrl = "http://192.168.0.10:8000/api/v1";
    c.deviceUid = "ESP32-NODE-01";
    c.deviceUsername = "esp32-node-01";
    c.devicePassword = "DevicePass123!";
    return c;
}

// ---- Configuration (scenario 8) -------------------------------------------

void test_default_numeric_values_are_valid() {
    TEST_ASSERT_EQUAL_UINT32(0, validateConfig(validConfig()).size());
}

void test_missing_or_invalid_values_are_reported() {
    DeviceConfig c = validConfig();
    c.wifiSsid = "";
    c.apiBaseUrl = "192.168.0.10:8000";
    c.deviceUid = "bad uid";
    c.measurementIntervalMs = 500;  // faster than DHT22 allows
    c.retryMaxMs = 100;             // lower than retry base
    TEST_ASSERT_EQUAL_UINT32(5, validateConfig(c).size());
}

void test_set_and_get_fields_roundtrip_like_nvs() {
    DeviceConfig c = validConfig();
    DeviceConfig restored = validConfig();
    std::string error;
    TEST_ASSERT_TRUE(setConfigField(c, "interval_ms", "15000", error));
    TEST_ASSERT_TRUE(setConfigField(c, "switch_online_level", "high", error));
    TEST_ASSERT_TRUE(setConfigField(c, "ack_enabled", "off", error));
    TEST_ASSERT_TRUE(setConfigField(c, "api_url", "http://10.0.0.5:8000/api/v1/", error));
    TEST_ASSERT_EQUAL_STRING("http://10.0.0.5:8000/api/v1", c.apiBaseUrl.c_str());

    // Save = getConfigField(unmasked) for every key, load = setConfigField.
    for (const auto& key : configKeys()) {
        TEST_ASSERT_TRUE(setConfigField(restored, key, getConfigField(c, key, false), error));
    }
    TEST_ASSERT_EQUAL_UINT32(15000, restored.measurementIntervalMs);
    TEST_ASSERT_EQUAL_INT(1, restored.switchOnlineLevel);
    TEST_ASSERT_FALSE(restored.ackEnabled);
    TEST_ASSERT_EQUAL_STRING(c.devicePassword.c_str(), restored.devicePassword.c_str());
}

void test_invalid_field_input_is_refused() {
    DeviceConfig c = validConfig();
    std::string error;
    TEST_ASSERT_FALSE(setConfigField(c, "interval_ms", "ten", error));
    TEST_ASSERT_FALSE(setConfigField(c, "interval_ms", "-5", error));
    TEST_ASSERT_FALSE(setConfigField(c, "switch_online_level", "2", error));
    TEST_ASSERT_FALSE(setConfigField(c, "no_such_key", "1", error));
    TEST_ASSERT_EQUAL_UINT32(10000, c.measurementIntervalMs);  // unchanged
}

void test_secrets_are_masked_for_display() {
    const DeviceConfig c = validConfig();
    TEST_ASSERT_EQUAL_STRING("********", getConfigField(c, "wifi_pass", true).c_str());
    TEST_ASSERT_EQUAL_STRING("********", getConfigField(c, "device_pass", true).c_str());
    TEST_ASSERT_EQUAL_STRING("LabNet", getConfigField(c, "wifi_ssid", true).c_str());
}

static bool contains(const std::string& text, const char* part) {
    return text.find(part) != std::string::npos;
}

void test_echo_masks_passwords() {
    TEST_ASSERT_EQUAL_STRING("config set wifi_pass ********",
                             redactCommandForEcho("config set wifi_pass MyHomeWifi1").c_str());
    TEST_ASSERT_EQUAL_STRING("config set device_pass ********",
                             redactCommandForEcho("config set device_pass Pa55 with spaces").c_str());
    // Every spacing variant accepted by the parser.
    for (const char* line : {"config  set   wifi_pass   Hidden123", "configset wifi_pass Hidden123",
                             "config\tset wifi_pass Hidden123"}) {
        TEST_ASSERT_EQUAL_STRING("config set wifi_pass ********", redactCommandForEcho(line).c_str());
    }
    // An open network: there is nothing to hide.
    TEST_ASSERT_EQUAL_STRING("config set wifi_pass", redactCommandForEcho("config set wifi_pass").c_str());
}

void test_echo_keeps_non_sensitive_values() {
    for (const auto& key : configKeys()) {
        if (isSecretKey(key)) continue;
        const std::string line = "config set " + key + " Value 42";
        TEST_ASSERT_EQUAL_STRING(line.c_str(), redactCommandForEcho(line).c_str());
    }
    for (const char* line : {"help", "?", "status", "sensors", "queue", "sync", "config show", "config validate",
                             "config save", "config discard", "config reset", "diag switch on", "diag switch off",
                             "sim sensor temp", "ble", "ble pairing", "reboot"}) {
        TEST_ASSERT_EQUAL_STRING(line, redactCommandForEcho(line).c_str());
    }
}

void test_mistyped_password_commands_do_not_leak() {
    for (const char* line : {"config set wifi_pas Hidden123", "config set WIFI_PASS Hidden123",
                             "config set wifi_passHidden123", "config set wifi_pass=Hidden123",
                             "config set device_pass\tHidden123", "confg set wifi_pass Hidden123",
                             "config wifi_pass Hidden123", "Hidden123"}) {
        TEST_ASSERT_FALSE_MESSAGE(contains(redactCommandForEcho(line), "Hidden123"), line);
        std::string key;
        std::string value;
        std::string error;
        DeviceConfig c = validConfig();
        const std::string args = std::string(line).rfind("config ", 0) == 0 ? std::string(line).substr(7) : "";
        if (parseConfigSet(args, key, value)) {
            TEST_ASSERT_FALSE_MESSAGE(setConfigField(c, key, value, error), line);
            TEST_ASSERT_FALSE_MESSAGE(contains(error, "Hidden123"), line);
        }
    }
}

void test_masking_does_not_change_the_stored_password() {
    DeviceConfig c = validConfig();
    std::string key;
    std::string value;
    std::string error;
    TEST_ASSERT_TRUE(parseConfigSet("set wifi_pass  My home  Wifi1 ", key, value));
    TEST_ASSERT_TRUE(setConfigField(c, key, value, error));
    TEST_ASSERT_EQUAL_STRING("My home  Wifi1", c.wifiPassword.c_str());
    TEST_ASSERT_TRUE(parseConfigSet("set device_pass N3w-Secret!", key, value));
    TEST_ASSERT_TRUE(setConfigField(c, key, value, error));
    TEST_ASSERT_EQUAL_STRING("N3w-Secret!", getConfigField(c, "device_pass", false).c_str());  // written to NVS
    TEST_ASSERT_TRUE(contains(buildLoginPayload(c.deviceUsername, c.devicePassword), "N3w-Secret!"));
    TEST_ASSERT_FALSE(parseConfigSet("show", key, value));
}

void test_validation_errors_do_not_contain_passwords() {
    DeviceConfig c = validConfig();
    c.wifiPassword = "short77";
    c.devicePassword = std::string(129, 'Q');
    const auto errors = validateConfig(c);
    TEST_ASSERT_EQUAL_UINT32(2, errors.size());
    for (const auto& e : errors) {
        TEST_ASSERT_FALSE(contains(e, "short77"));
        TEST_ASSERT_FALSE(contains(e, "QQQ"));
    }
}

void test_server_replies_are_redacted() {
    DeviceConfig c = validConfig();
    c.devicePassword = "a\"b\\c-Secret";
    const std::string payload = buildLoginPayload(c.deviceUsername, c.devicePassword);
    const std::string safe = redactSecrets("502 for " + payload + " and " + c.wifiPassword, c);
    TEST_ASSERT_FALSE(contains(safe, "Secret"));
    TEST_ASSERT_FALSE(contains(safe, "password123"));
    TEST_ASSERT_TRUE(contains(safe, "esp32-node-01"));
    TEST_ASSERT_EQUAL_STRING("Invalid username or password.",
                             redactSecrets("Invalid username or password.", c).c_str());
    c.devicePassword = "";
    c.wifiPassword = "";
    TEST_ASSERT_EQUAL_STRING("unchanged", redactSecrets("unchanged", c).c_str());
    c.devicePassword = "*";  // must terminate
    TEST_ASSERT_EQUAL_STRING("x********", redactSecrets("x*", c).c_str());
}

// ---- Sensor validation (scenario 6) ----------------------------------------

void test_sensor_values_are_validated() {
    const SensorLimits limits;
    TEST_ASSERT_EQUAL(ReadingStatus::Ok, validateTemperature(true, 22.4f, limits));
    TEST_ASSERT_EQUAL(ReadingStatus::NotANumber, validateTemperature(true, NAN, limits));
    TEST_ASSERT_EQUAL(ReadingStatus::OutOfRange, validateTemperature(true, 150.0f, limits));
    TEST_ASSERT_EQUAL(ReadingStatus::SensorUnavailable, validateTemperature(false, 22.0f, limits));

    TEST_ASSERT_EQUAL(ReadingStatus::Ok, validateLight(true, 0.0f, limits));
    TEST_ASSERT_EQUAL(ReadingStatus::Ok, validateLight(true, 480.5f, limits));
    TEST_ASSERT_EQUAL(ReadingStatus::OutOfRange, validateLight(true, -2.0f, limits));  // BH1750 error code
    TEST_ASSERT_EQUAL(ReadingStatus::NotANumber, validateLight(true, INFINITY, limits));
}

void test_rounding_for_json() {
    TEST_ASSERT_EQUAL_DOUBLE(23.4, roundTo(23.399999618530273, 2));
    TEST_ASSERT_EQUAL_DOUBLE(480.57, roundTo(480.566666, 2));
}

// ---- Network switch (GPIO4) --------------------------------------------------

void test_switch_initial_state_is_taken_immediately() {
    SwitchDebouncer d(50);
    TEST_ASSERT_TRUE(d.update(kLevelLow, 1000));
    TEST_ASSERT_EQUAL_INT(kLevelLow, d.stableLevel());
}

void test_switch_bounce_is_filtered() {
    SwitchDebouncer d(50);
    d.update(kLevelHigh, 0);
    TEST_ASSERT_FALSE(d.update(kLevelLow, 10));
    TEST_ASSERT_FALSE(d.update(kLevelHigh, 15));  // bounce
    TEST_ASSERT_FALSE(d.update(kLevelLow, 20));
    TEST_ASSERT_FALSE(d.update(kLevelLow, 60));   // only 40 ms stable
    TEST_ASSERT_TRUE(d.update(kLevelLow, 75));    // 55 ms stable -> accepted
    TEST_ASSERT_EQUAL_INT(kLevelLow, d.stableLevel());
}

void test_switch_works_across_millis_overflow() {
    SwitchDebouncer d(50);
    d.update(kLevelHigh, 0xFFFFFFF0u);
    d.update(kLevelLow, 0xFFFFFFF5u);
    TEST_ASSERT_TRUE(d.update(kLevelLow, 0x00000030u));
}

void test_switch_interpretation_is_configurable() {
    TEST_ASSERT_TRUE(isNetworkAllowed(kLevelLow, 0));
    TEST_ASSERT_FALSE(isNetworkAllowed(kLevelHigh, 0));
    TEST_ASSERT_TRUE(isNetworkAllowed(kLevelHigh, 1));  // inverted wiring
    TEST_ASSERT_FALSE(isNetworkAllowed(kLevelLow, 1));
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_default_numeric_values_are_valid);
    RUN_TEST(test_missing_or_invalid_values_are_reported);
    RUN_TEST(test_set_and_get_fields_roundtrip_like_nvs);
    RUN_TEST(test_invalid_field_input_is_refused);
    RUN_TEST(test_secrets_are_masked_for_display);
    RUN_TEST(test_echo_masks_passwords);
    RUN_TEST(test_echo_keeps_non_sensitive_values);
    RUN_TEST(test_mistyped_password_commands_do_not_leak);
    RUN_TEST(test_masking_does_not_change_the_stored_password);
    RUN_TEST(test_validation_errors_do_not_contain_passwords);
    RUN_TEST(test_server_replies_are_redacted);
    RUN_TEST(test_sensor_values_are_validated);
    RUN_TEST(test_rounding_for_json);
    RUN_TEST(test_switch_initial_state_is_taken_immediately);
    RUN_TEST(test_switch_bounce_is_filtered);
    RUN_TEST(test_switch_works_across_millis_overflow);
    RUN_TEST(test_switch_interpretation_is_configurable);
    return UNITY_END();
}
