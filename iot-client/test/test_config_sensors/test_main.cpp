// Host-side unit tests: configuration validation/editing, sensor validation, switch logic.
#include <unity.h>

#include <cmath>
#include <string>

#include "device_config.h"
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
    RUN_TEST(test_sensor_values_are_validated);
    RUN_TEST(test_rounding_for_json);
    RUN_TEST(test_switch_initial_state_is_taken_immediately);
    RUN_TEST(test_switch_bounce_is_filtered);
    RUN_TEST(test_switch_works_across_millis_overflow);
    RUN_TEST(test_switch_interpretation_is_configurable);
    return UNITY_END();
}
