// Host-side unit tests: retry backoff, HTTP response interpretation, timestamps.
#include <unity.h>

#include "backoff.h"
#include "delivery_policy.h"
#include "iso_time.h"

using namespace iot;

void setUp() {}
void tearDown() {}

// ---- Exponential backoff with jitter (scenario 5) --------------------------

void test_backoff_ceiling_grows_exponentially_and_saturates() {
    const BackoffPolicy p{2000, 60000};
    TEST_ASSERT_EQUAL_UINT32(0, exponentialCeilingMs(0, p));
    TEST_ASSERT_EQUAL_UINT32(2000, exponentialCeilingMs(1, p));
    TEST_ASSERT_EQUAL_UINT32(4000, exponentialCeilingMs(2, p));
    TEST_ASSERT_EQUAL_UINT32(8000, exponentialCeilingMs(3, p));
    TEST_ASSERT_EQUAL_UINT32(32000, exponentialCeilingMs(5, p));
    TEST_ASSERT_EQUAL_UINT32(60000, exponentialCeilingMs(6, p));
    TEST_ASSERT_EQUAL_UINT32(60000, exponentialCeilingMs(1000, p));  // no overflow
}

void test_backoff_jitter_stays_within_half_and_full_ceiling() {
    const BackoffPolicy p{2000, 60000};
    for (uint32_t attempt = 1; attempt <= 10; ++attempt) {
        const uint32_t ceiling = exponentialCeilingMs(attempt, p);
        const uint32_t randoms[] = {0u, 1u, 12345u, 0x7FFFFFFFu, 0xFFFFFFFFu};
        for (uint32_t r : randoms) {
            const uint32_t d = backoffWithJitterMs(attempt, p, r);
            TEST_ASSERT_TRUE(d >= ceiling / 2);
            TEST_ASSERT_TRUE(d <= ceiling);
        }
    }
}

void test_backoff_jitter_differs_for_different_random_values() {
    const BackoffPolicy p{2000, 60000};
    TEST_ASSERT_NOT_EQUAL(backoffWithJitterMs(4, p, 1), backoffWithJitterMs(4, p, 7777));
}

// ---- Submit response classification (mirrors app/api/v1/telemetry.py) -------

void test_submit_201_accepted_releases_message() {
    TEST_ASSERT_EQUAL(SubmitOutcome::Accepted, classifySubmitResponse(201, true, false));
    TEST_ASSERT_TRUE(isStoredOnServer(SubmitOutcome::Accepted));
}

void test_submit_200_duplicate_releases_message() {
    TEST_ASSERT_EQUAL(SubmitOutcome::Duplicate, classifySubmitResponse(200, true, true));
    TEST_ASSERT_TRUE(isStoredOnServer(SubmitOutcome::Duplicate));
}

void test_submit_success_without_valid_body_is_not_trusted() {
    TEST_ASSERT_EQUAL(SubmitOutcome::Transient, classifySubmitResponse(201, false, false));
    TEST_ASSERT_EQUAL(SubmitOutcome::Transient, classifySubmitResponse(200, false, false));
    TEST_ASSERT_EQUAL(SubmitOutcome::Transient, classifySubmitResponse(200, true, false));
}

void test_submit_network_errors_and_5xx_are_transient() {
    TEST_ASSERT_EQUAL(SubmitOutcome::Transient, classifySubmitResponse(-1, false, false));   // refused
    TEST_ASSERT_EQUAL(SubmitOutcome::Transient, classifySubmitResponse(-11, false, false));  // timeout
    TEST_ASSERT_EQUAL(SubmitOutcome::Transient, classifySubmitResponse(500, true, false));
    TEST_ASSERT_EQUAL(SubmitOutcome::Transient, classifySubmitResponse(503, false, false));
    TEST_ASSERT_EQUAL(SubmitOutcome::Transient, classifySubmitResponse(429, false, false));
    TEST_ASSERT_FALSE(isStoredOnServer(SubmitOutcome::Transient));
}

void test_submit_auth_and_configuration_errors_keep_data() {
    TEST_ASSERT_EQUAL(SubmitOutcome::AuthRequired, classifySubmitResponse(401, true, false));
    TEST_ASSERT_EQUAL(SubmitOutcome::DeviceBlocked, classifySubmitResponse(403, true, false));
    TEST_ASSERT_EQUAL(SubmitOutcome::DeviceBlocked, classifySubmitResponse(404, true, false));
    TEST_ASSERT_EQUAL(SubmitOutcome::DeviceBlocked, classifySubmitResponse(409, true, false));
    TEST_ASSERT_EQUAL(SubmitOutcome::DeviceBlocked, classifySubmitResponse(405, false, false));
}

void test_submit_validation_errors_are_permanent() {
    TEST_ASSERT_EQUAL(SubmitOutcome::PermanentReject, classifySubmitResponse(422, true, false));
    TEST_ASSERT_EQUAL(SubmitOutcome::PermanentReject, classifySubmitResponse(400, true, false));
}

void test_ack_classification() {
    TEST_ASSERT_EQUAL(AckOutcome::Acknowledged, classifyAckResponse(200));
    TEST_ASSERT_EQUAL(AckOutcome::AuthRequired, classifyAckResponse(401));
    TEST_ASSERT_EQUAL(AckOutcome::DeviceBlocked, classifyAckResponse(403));
    TEST_ASSERT_EQUAL(AckOutcome::Transient, classifyAckResponse(404));
    TEST_ASSERT_EQUAL(AckOutcome::Transient, classifyAckResponse(-1));
    TEST_ASSERT_EQUAL(AckOutcome::Transient, classifyAckResponse(500));
}

// ---- ISO-8601 timestamps ----------------------------------------------------

void test_iso8601_formatting() {
    TEST_ASSERT_EQUAL_STRING("1970-01-01T00:00:00Z", formatIso8601Utc(0).c_str());
    TEST_ASSERT_EQUAL_STRING("2026-12-15T16:30:00Z", formatIso8601Utc(1797352200).c_str());
    TEST_ASSERT_EQUAL_STRING("2024-02-29T23:59:59Z", formatIso8601Utc(1709251199).c_str());  // leap day
}

void test_clock_plausibility_rejects_unsynchronized_time() {
    TEST_ASSERT_FALSE(isPlausibleEpoch(0));
    TEST_ASSERT_FALSE(isPlausibleEpoch(3600));  // ESP32 clock 1 h after boot without NTP
    TEST_ASSERT_TRUE(isPlausibleEpoch(1797352200));
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_backoff_ceiling_grows_exponentially_and_saturates);
    RUN_TEST(test_backoff_jitter_stays_within_half_and_full_ceiling);
    RUN_TEST(test_backoff_jitter_differs_for_different_random_values);
    RUN_TEST(test_submit_201_accepted_releases_message);
    RUN_TEST(test_submit_200_duplicate_releases_message);
    RUN_TEST(test_submit_success_without_valid_body_is_not_trusted);
    RUN_TEST(test_submit_network_errors_and_5xx_are_transient);
    RUN_TEST(test_submit_auth_and_configuration_errors_keep_data);
    RUN_TEST(test_submit_validation_errors_are_permanent);
    RUN_TEST(test_ack_classification);
    RUN_TEST(test_iso8601_formatting);
    RUN_TEST(test_clock_plausibility_rejects_unsynchronized_time);
    return UNITY_END();
}
