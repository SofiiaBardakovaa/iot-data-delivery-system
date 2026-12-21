// Host-side unit tests: persistent queue (Store-and-Forward), record codec, API payloads.
// MemoryFileStore stands in for LittleFS; re-creating MessageQueue over the same
// store simulates an ESP32 reboot (flash content survives, RAM is lost).
#include <unity.h>

#include <cstring>
#include <string>

#include "memory_file_store.h"
#include "message_queue.h"
#include "telemetry_record.h"

using namespace iot;

static const int64_t kNow = 1797847200;  // 2026-12-21T10:00:00Z

static TelemetryRecord makeRecord(uint32_t seq, int64_t epoch = kNow) {
    TelemetryRecord r;
    r.messageUid = buildMessageUid("ESP32-NODE-01", 0x1a2b3c4d, 7, seq);
    r.temperature = 21.5 + seq;
    r.lightLevel = 300.25 + seq;
    r.collectedAtEpoch = epoch;
    r.bootId = 7;
    r.uptimeSec = 100 + seq;
    return r;
}

void setUp() {}
void tearDown() {}

// ---- Message identifiers ----------------------------------------------------

void test_message_uid_format_matches_backend_pattern() {
    const std::string uid = buildMessageUid("ESP32-NODE-01", 0x1a2b3c4d, 12, 37);
    TEST_ASSERT_EQUAL_STRING("ESP32-NODE-01-1a2b3c4d-12-37", uid.c_str());
    TEST_ASSERT_TRUE(isValidMessageUid(uid));
    TEST_ASSERT_FALSE(isValidMessageUid("ab"));
    TEST_ASSERT_FALSE(isValidMessageUid("bad uid with spaces"));
    // Longest device_uid (64) still fits into message_uid (max 128).
    TEST_ASSERT_TRUE(isValidMessageUid(buildMessageUid(std::string(64, 'A'), 0xFFFFFFFF, 0xFFFFFFFF, 0xFFFFFFFF)));
}

// ---- Record codec -----------------------------------------------------------

void test_record_roundtrip_preserves_all_fields() {
    TelemetryRecord r = makeRecord(3);
    r.failedAttempts = 4;
    r.lastRetryDelayMs = 12345;
    TelemetryRecord decoded;
    std::string error;
    TEST_ASSERT_TRUE(decodeRecord(encodeRecord(r), decoded, error));
    TEST_ASSERT_EQUAL_STRING(r.messageUid.c_str(), decoded.messageUid.c_str());
    TEST_ASSERT_EQUAL_DOUBLE(24.5, decoded.temperature);
    TEST_ASSERT_EQUAL_DOUBLE(303.25, decoded.lightLevel);
    TEST_ASSERT_TRUE(decoded.collectedAtEpoch == kNow);
    TEST_ASSERT_EQUAL_UINT32(4, decoded.failedAttempts);
    TEST_ASSERT_EQUAL_UINT32(12345, decoded.lastRetryDelayMs);
}

void test_corrupted_records_are_detected() {
    TelemetryRecord out;
    std::string error;
    TEST_ASSERT_FALSE(decodeRecord("", out, error));
    TEST_ASSERT_FALSE(decodeRecord("{\"v\":1,\"uid\":\"ESP32-NODE-01-1-1-1\",\"t\":2", out, error));  // truncated
    TEST_ASSERT_FALSE(decodeRecord("{\"v\":1,\"t\":1,\"l\":2,\"ts\":0,\"boot\":1,\"up\":1}", out, error));  // no uid
    TEST_ASSERT_FALSE(decodeRecord("{\"v\":99}", out, error));
    TEST_ASSERT_FALSE(decodeRecord("\xff\xfe garbage", out, error));
}

// ---- Backend contract -------------------------------------------------------

// Must stay identical to iot-client/test/fixtures/telemetry_payload.json, which
// tests/test_iot_client_contract.py posts to the real FastAPI application.
static const char* kExpectedFirstAttempt =
    "{\"message_uid\":\"ESP32-NODE-01-1a2b3c4d-7-1\",\"device_uid\":\"ESP32-NODE-01\",\"temperature\":22.5,"
    "\"light_level\":301.25,\"priority\":\"normal\",\"source\":\"esp32_direct\","
    "\"collected_at\":\"2026-12-21T10:00:00Z\",\"attempt_number\":1}";

void test_telemetry_payload_matches_backend_schema() {
    const std::string json = buildTelemetryPayload(makeRecord(1), "ESP32-NODE-01");
    TEST_ASSERT_EQUAL_STRING(kExpectedFirstAttempt, json.c_str());
}

void test_retry_payload_keeps_uid_and_reports_backoff() {
    TelemetryRecord r = makeRecord(1);
    r.failedAttempts = 2;
    r.lastRetryDelayMs = 4321;
    const std::string json = buildTelemetryPayload(r, "ESP32-NODE-01");
    TEST_ASSERT_NOT_NULL(strstr(json.c_str(), "\"message_uid\":\"ESP32-NODE-01-1a2b3c4d-7-1\""));
    TEST_ASSERT_NOT_NULL(strstr(json.c_str(), "\"attempt_number\":3"));
    TEST_ASSERT_NOT_NULL(strstr(json.c_str(), "\"retry_delay_seconds\":4.321"));
}

void test_parse_backend_responses() {
    SubmitResponse sr;
    TEST_ASSERT_TRUE(parseSubmitResponse(
        "{\"status\":\"duplicate\",\"is_duplicate\":true,\"message\":\"x\",\"telemetry\":{\"id\":"
        "\"6f1c2b9e-0000-4000-8000-000000000001\",\"delivery_status\":\"received\"}}",
        sr));
    TEST_ASSERT_TRUE(sr.isDuplicate);
    TEST_ASSERT_EQUAL_STRING("6f1c2b9e-0000-4000-8000-000000000001", sr.telemetryId.c_str());
    TEST_ASSERT_FALSE(parseSubmitResponse("{\"error\":{\"code\":\"not_found\",\"message\":\"Unknown\"}}", sr));

    LoginResponse lr;
    TEST_ASSERT_TRUE(parseLoginResponse(
        "{\"access_token\":\"abc.def.ghi\",\"token_type\":\"bearer\",\"expires_in\":3600,"
        "\"user\":{\"role\":\"device\",\"device_id\":\"11111111-2222-3333-4444-555555555555\"}}",
        lr));
    TEST_ASSERT_EQUAL_STRING("abc.def.ghi", lr.accessToken.c_str());
    TEST_ASSERT_EQUAL_UINT32(3600, lr.expiresInSec);
    TEST_ASSERT_EQUAL_STRING("11111111-2222-3333-4444-555555555555", lr.deviceId.c_str());

    TEST_ASSERT_EQUAL_STRING("Unknown device 'X'.",
                             parseErrorMessage("{\"error\":{\"code\":\"not_found\",\"message\":\"Unknown device 'X'.\"}}")
                                 .c_str());
}

void test_event_payload() {
    const std::string json = buildEventPayload("connected", kNow, "ESP32 Wi-Fi connected", {{"buffered_messages", 5}});
    TEST_ASSERT_EQUAL_STRING(
        "{\"event_type\":\"connected\",\"occurred_at\":\"2026-12-21T10:00:00Z\",\"description\":\"ESP32 Wi-Fi "
        "connected\",\"metadata\":{\"buffered_messages\":5}}",
        json.c_str());
}

// ---- Persistent queue -------------------------------------------------------

void test_queue_is_fifo_and_removes_only_confirmed_messages() {
    MemoryFileStore fs;
    MessageQueue q(fs, 100);
    TEST_ASSERT_TRUE(q.begin());
    for (uint32_t i = 1; i <= 3; ++i) {
        TEST_ASSERT_EQUAL(EnqueueResult::Ok, q.enqueue(makeRecord(i)));
    }
    TEST_ASSERT_EQUAL_UINT32(3, q.size());

    TelemetryRecord r;
    uint32_t key = 0;
    TEST_ASSERT_TRUE(q.peekOldest(r, key));
    TEST_ASSERT_EQUAL_STRING(makeRecord(1).messageUid.c_str(), r.messageUid.c_str());
    // Peeking (= sending) does not delete anything.
    TEST_ASSERT_EQUAL_UINT32(3, q.size());
    TEST_ASSERT_TRUE(q.peekOldest(r, key));
    TEST_ASSERT_EQUAL_STRING(makeRecord(1).messageUid.c_str(), r.messageUid.c_str());

    TEST_ASSERT_TRUE(q.remove(key));  // confirmed delivery
    TEST_ASSERT_TRUE(q.peekOldest(r, key));
    TEST_ASSERT_EQUAL_STRING(makeRecord(2).messageUid.c_str(), r.messageUid.c_str());
    TEST_ASSERT_EQUAL_UINT32(2, q.size());
}

void test_queue_survives_reboot_and_keeps_uid_and_attempts() {
    MemoryFileStore fs;
    {
        MessageQueue q(fs, 100);
        q.begin();
        for (uint32_t i = 1; i <= 5; ++i) {
            q.enqueue(makeRecord(i));
        }
        TelemetryRecord r;
        uint32_t key = 0;
        q.peekOldest(r, key);
        r.failedAttempts = 3;  // failed retries before the reboot
        r.lastRetryDelayMs = 8000;
        TEST_ASSERT_TRUE(q.update(key, r));
    }  // <- "power off"

    MessageQueue afterReboot(fs, 100);
    TEST_ASSERT_TRUE(afterReboot.begin());
    TEST_ASSERT_EQUAL_UINT32(5, afterReboot.size());
    TelemetryRecord r;
    uint32_t key = 0;
    TEST_ASSERT_TRUE(afterReboot.peekOldest(r, key));
    TEST_ASSERT_EQUAL_STRING(makeRecord(1).messageUid.c_str(), r.messageUid.c_str());  // same UID
    TEST_ASSERT_EQUAL_UINT32(3, r.failedAttempts);

    // New messages after reboot get new keys, after the recovered ones.
    TEST_ASSERT_EQUAL(EnqueueResult::Ok, afterReboot.enqueue(makeRecord(6)));
    for (int i = 0; i < 5; ++i) {
        afterReboot.peekOldest(r, key);
        afterReboot.remove(key);
    }
    afterReboot.peekOldest(r, key);
    TEST_ASSERT_EQUAL_STRING(makeRecord(6).messageUid.c_str(), r.messageUid.c_str());
}

void test_queue_capacity_never_overwrites_old_data() {
    MemoryFileStore fs;
    MessageQueue q(fs, 10);
    q.begin();
    for (uint32_t i = 1; i <= 10; ++i) {
        TEST_ASSERT_EQUAL(EnqueueResult::Ok, q.enqueue(makeRecord(i)));
    }
    TEST_ASSERT_EQUAL(EnqueueResult::QueueFull, q.enqueue(makeRecord(11)));
    TelemetryRecord r;
    uint32_t key = 0;
    q.peekOldest(r, key);
    TEST_ASSERT_EQUAL_STRING(makeRecord(1).messageUid.c_str(), r.messageUid.c_str());
}

void test_queue_reports_storage_errors() {
    MemoryFileStore fs;
    MessageQueue q(fs, 10);
    q.begin();
    fs.failWrites = true;
    TEST_ASSERT_EQUAL(EnqueueResult::IoError, q.enqueue(makeRecord(1)));
    TEST_ASSERT_EQUAL_UINT32(0, q.size());
}

void test_corrupted_record_is_quarantined_not_deleted() {
    MemoryFileStore fs;
    MessageQueue q(fs, 10);
    q.begin();
    q.enqueue(makeRecord(1));
    q.enqueue(makeRecord(2));
    fs.files[MessageQueue::pendingPath(1)] = "{\"v\":1,\"uid\":\"trunc";  // simulated power loss damage

    MessageQueue afterReboot(fs, 10);
    afterReboot.begin();
    TelemetryRecord r;
    uint32_t key = 0;
    TEST_ASSERT_TRUE(afterReboot.peekOldest(r, key));
    TEST_ASSERT_EQUAL_STRING(makeRecord(2).messageUid.c_str(), r.messageUid.c_str());
    TEST_ASSERT_EQUAL_UINT32(1, afterReboot.quarantinedCount());
    TEST_ASSERT_TRUE(fs.exists("/bad/0000000001.json"));  // kept for diagnostics
}

void test_interrupted_atomic_write_is_recovered() {
    MemoryFileStore fs;
    {
        MessageQueue q(fs, 10);
        q.begin();
        q.enqueue(makeRecord(1));
    }
    // Power loss after writing the temp file of record 2 but before rename.
    fs.files["/q/0000000002.json.tmp"] = encodeRecord(makeRecord(2));
    // Power loss while rewriting record 1: old complete file still exists.
    fs.files["/q/0000000001.json.tmp"] = "{\"v\":1,";

    MessageQueue q(fs, 10);
    q.begin();
    TEST_ASSERT_EQUAL_UINT32(2, q.size());
    TEST_ASSERT_FALSE(fs.exists("/q/0000000001.json.tmp"));
    TelemetryRecord r;
    uint32_t key = 0;
    q.peekOldest(r, key);
    TEST_ASSERT_EQUAL_STRING(makeRecord(1).messageUid.c_str(), r.messageUid.c_str());
}

void test_permanently_rejected_record_moves_to_rej() {
    MemoryFileStore fs;
    MessageQueue q(fs, 10);
    q.begin();
    q.enqueue(makeRecord(1));
    q.enqueue(makeRecord(2));
    TelemetryRecord r;
    uint32_t key = 0;
    q.peekOldest(r, key);
    TEST_ASSERT_TRUE(q.reject(key));
    TEST_ASSERT_EQUAL_UINT32(1, q.size());
    TEST_ASSERT_EQUAL_UINT32(1, q.rejectedCount());
    TEST_ASSERT_TRUE(fs.exists("/rej/0000000001.json"));
}

void test_timestamps_are_resolved_from_uptime_of_same_boot() {
    MemoryFileStore fs;
    MessageQueue q(fs, 10);
    q.begin();
    TelemetryRecord sameBoot = makeRecord(1, 0);  // measured before NTP, boot 7, uptime 101 s
    TelemetryRecord oldBoot = makeRecord(2, 0);
    oldBoot.bootId = 6;  // previous boot never had a valid clock
    TelemetryRecord known = makeRecord(3);
    q.enqueue(sameBoot);
    q.enqueue(oldBoot);
    q.enqueue(known);
    TEST_ASSERT_TRUE(q.needsTimestampResolution());

    const TimestampResolution res = q.resolveTimestamps(7, kNow, 161);  // 60 s later
    TEST_ASSERT_EQUAL_UINT32(1, res.resolved);
    TEST_ASSERT_EQUAL_UINT32(1, res.unresolvable);
    TEST_ASSERT_EQUAL_UINT32(2, q.size());

    TelemetryRecord r;
    uint32_t key = 0;
    q.peekOldest(r, key);
    TEST_ASSERT_TRUE(r.collectedAtEpoch == kNow - 60);
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_message_uid_format_matches_backend_pattern);
    RUN_TEST(test_record_roundtrip_preserves_all_fields);
    RUN_TEST(test_corrupted_records_are_detected);
    RUN_TEST(test_telemetry_payload_matches_backend_schema);
    RUN_TEST(test_retry_payload_keeps_uid_and_reports_backoff);
    RUN_TEST(test_parse_backend_responses);
    RUN_TEST(test_event_payload);
    RUN_TEST(test_queue_is_fifo_and_removes_only_confirmed_messages);
    RUN_TEST(test_queue_survives_reboot_and_keeps_uid_and_attempts);
    RUN_TEST(test_queue_capacity_never_overwrites_old_data);
    RUN_TEST(test_queue_reports_storage_errors);
    RUN_TEST(test_corrupted_record_is_quarantined_not_deleted);
    RUN_TEST(test_interrupted_atomic_write_is_recovered);
    RUN_TEST(test_permanently_rejected_record_moves_to_rej);
    RUN_TEST(test_timestamps_are_resolved_from_uptime_of_same_boot);
    return UNITY_END();
}
