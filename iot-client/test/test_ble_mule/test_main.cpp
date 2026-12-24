// Host-side tests of the BLE Data Mule protocol (device side). No radio is involved.
#include <unity.h>

#include <map>
#include <string>
#include <vector>

#include "memory_file_store.h"
#include "mule_protocol.h"
#include "sha256.h"

using namespace iot;
using namespace iot::mule;

static const std::string kKey = "0123456789abcdef";
static const std::string kNonce = "ABCDEFGHIJKLMNOP";
static const std::string kUid = "ESP32-NODE-01";

static std::string u32(uint32_t v) {
    std::string s;
    for (int i = 0; i < 4; ++i) s.push_back(static_cast<char>((v >> (8 * i)) & 0xFF));
    return s;
}
static std::string listCommand(uint32_t after, uint16_t limit) {
    std::string s(1, static_cast<char>(kList));
    s += u32(after);
    s.push_back(static_cast<char>(limit & 0xFF));
    s.push_back(static_cast<char>(limit >> 8));
    return s;
}
static std::string receipt(uint8_t command, uint32_t key, const std::string& uid) {
    return std::string(1, static_cast<char>(command)) + u32(key) + uidDigest(uid);
}

struct Bench {
    MemoryFileStore store;
    MessageQueue queue{store, 500};
    Peripheral device{queue};
    std::vector<std::string> frames;

    explicit Bench(size_t records, size_t mtu = 247) {
        queue.begin();
        for (size_t i = 1; i <= records; ++i) add(i);
        device.configure(kUid, kKey);
        device.onConnect(kNonce);
        device.setMaxFrame(mtu - 3);
    }
    void add(uint32_t seq, int64_t epoch = 1797847200) {
        TelemetryRecord r;
        r.messageUid = uidOf(seq);
        r.temperature = 20 + seq;
        r.collectedAtEpoch = epoch;
        queue.enqueue(r);
    }
    static std::string uidOf(uint32_t seq) { return buildMessageUid(kUid, 0xABCD, 1, seq); }
    void run(const std::string& command) {
        frames.clear();
        device.onCommand(command);
        while (device.pump([this](const std::string& f) { frames.push_back(f); return true; })) {}
    }
    void authenticate() { run(std::string(1, static_cast<char>(kAuth)) + proofFor(kKey, kNonce, kUid)); }
    int status() const { return frames.empty() ? -1 : static_cast<uint8_t>(frames[0][2]); }
    std::map<uint32_t, std::string> bodies() const {
        std::map<uint32_t, std::string> out;
        for (const auto& f : frames) {
            if (static_cast<uint8_t>(f[0]) == kChunk) {
                const uint32_t key = static_cast<uint8_t>(f[1]) | (static_cast<uint8_t>(f[2]) << 8);
                out[key] += f.substr(kChunkHeader);
            }
        }
        return out;
    }
};

void setUp() {}
void tearDown() {}

void test_crypto_matches_published_vectors() {
    TEST_ASSERT_EQUAL_STRING("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad", toHex(sha256("abc")).c_str());
    TEST_ASSERT_EQUAL_STRING("e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855", toHex(sha256("")).c_str());
    // RFC 4231, test case 2
    TEST_ASSERT_EQUAL_STRING("5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843",
                             toHex(hmacSha256("Jefe", "what do ya want for nothing?")).c_str());
    TEST_ASSERT_EQUAL_HEX32(0xCBF43926, crc32("123456789"));
}

void test_commands_require_authentication() {
    Bench b(2);
    b.run(listCommand(0, 10));
    TEST_ASSERT_EQUAL(1, b.frames.size());
    TEST_ASSERT_EQUAL(kAuthRequired, b.status());
    b.run(receipt(kConfirm, 1, Bench::uidOf(1)));
    TEST_ASSERT_EQUAL(kAuthRequired, b.status());
    TEST_ASSERT_EQUAL(2, b.queue.size());
    b.run(std::string(1, static_cast<char>(kAuth)) + proofFor("another-key-0000", kNonce, kUid));
    TEST_ASSERT_EQUAL(kAuthRequired, b.status());
    b.authenticate();
    TEST_ASSERT_EQUAL(kOk, b.status());
}

void test_proof_cannot_be_replayed_in_the_next_connection() {
    Bench b(1);
    const std::string recorded = std::string(1, static_cast<char>(kAuth)) + proofFor(kKey, kNonce, kUid);
    b.device.onDisconnect();
    b.device.onConnect("another-nonce-16");
    b.run(recorded);
    TEST_ASSERT_EQUAL(kAuthRequired, b.status());
}

void test_unprovisioned_key_never_authenticates() {
    Bench b(1);
    b.device.configure(kUid, "");
    b.run(std::string(1, static_cast<char>(kAuth)) + proofFor("", kNonce, kUid));
    TEST_ASSERT_EQUAL(kAuthRequired, b.status());
}

void test_records_are_chunked_and_verifiable_for_every_mtu() {
    for (size_t mtu : {23u, 64u, 185u, 247u, 517u}) {
        Bench b(3, mtu);
        b.authenticate();
        b.run(listCommand(0, 10));
        for (const auto& f : b.frames) TEST_ASSERT_LESS_OR_EQUAL(mtu - 3, f.size());
        const auto bodies = b.bodies();
        TEST_ASSERT_EQUAL(3, bodies.size());
        for (const auto& kv : bodies) {
            const std::string json = kv.second.substr(0, kv.second.size() - 4);
            TEST_ASSERT_EQUAL_STRING(u32(crc32(json)).c_str(), kv.second.substr(kv.second.size() - 4).c_str());
            TEST_ASSERT_TRUE(json.find("\"source\":\"android_sync\"") != std::string::npos);
        }
    }
}

void test_listing_is_paged_with_a_cursor() {
    Bench b(5);
    b.authenticate();
    b.run(listCommand(0, 2));
    TEST_ASSERT_EQUAL(2, b.bodies().size());
    const std::string end = b.frames.back();
    TEST_ASSERT_EQUAL_HEX8(kListEnd, static_cast<uint8_t>(end[0]));
    TEST_ASSERT_EQUAL(3, static_cast<uint8_t>(end[3]));  // remaining
    b.run(listCommand(2, 10));
    TEST_ASSERT_EQUAL(3, b.bodies().size());
    TEST_ASSERT_EQUAL(0, static_cast<uint8_t>(b.frames.back()[3]));
}

void test_received_keeps_the_record_and_confirm_deletes_it() {
    Bench b(2);
    b.authenticate();
    b.run(receipt(kReceived, 1, Bench::uidOf(1)));
    TEST_ASSERT_EQUAL(kOk, b.status());
    TEST_ASSERT_EQUAL(2, b.queue.size());
    b.run(receipt(kConfirm, 1, Bench::uidOf(1)));
    TEST_ASSERT_EQUAL(kOk, b.status());
    TEST_ASSERT_EQUAL(1, b.queue.size());
    b.run(receipt(kConfirm, 1, Bench::uidOf(1)));  // repeated confirmation is harmless
    TEST_ASSERT_EQUAL(kNotFound, b.status());
    TEST_ASSERT_EQUAL(1, b.queue.size());
}

void test_confirm_for_a_reused_key_does_not_delete_a_new_record() {
    Bench b(1);
    b.queue.remove(1);
    MessageQueue rebooted(b.store, 500);  // empty queue: keys start from 1 again
    rebooted.begin();
    TelemetryRecord fresh;
    fresh.messageUid = Bench::uidOf(99);
    fresh.collectedAtEpoch = 1797847200;
    rebooted.enqueue(fresh);
    Peripheral device(rebooted);
    device.configure(kUid, kKey);
    device.onConnect(kNonce);
    device.onCommand(std::string(1, static_cast<char>(kAuth)) + proofFor(kKey, kNonce, kUid));
    device.onCommand(receipt(kConfirm, 1, Bench::uidOf(1)));
    std::vector<std::string> frames;
    while (device.pump([&](const std::string& f) { frames.push_back(f); return true; })) {}
    TEST_ASSERT_EQUAL(kMismatch, static_cast<uint8_t>(frames.back()[2]));
    TEST_ASSERT_EQUAL(1, rebooted.size());
}

void test_records_without_time_are_reported_not_sent() {
    Bench b(1);
    b.add(2, 0);
    b.authenticate();
    b.run(listCommand(0, 10));
    TEST_ASSERT_EQUAL(1, b.bodies().size());
    TEST_ASSERT_EQUAL(1, static_cast<uint8_t>(b.frames.back()[9]));
}

void test_full_transport_buffer_does_not_lose_frames() {
    Bench b(3, 64);
    b.authenticate();
    b.device.onCommand(listCommand(0, 10));
    int attempt = 0;
    b.frames.clear();
    while (b.device.pump([&](const std::string& f) {
        if (++attempt % 3 == 0) return false;
        b.frames.push_back(f);
        return true;
    })) {}
    TEST_ASSERT_EQUAL(3, b.bodies().size());
    for (const auto& kv : b.bodies()) {
        const std::string json = kv.second.substr(0, kv.second.size() - 4);
        TEST_ASSERT_TRUE(u32(crc32(json)) == kv.second.substr(kv.second.size() - 4));
    }
}

void test_disconnect_during_transfer_keeps_queue_and_requires_new_auth() {
    Bench b(3, 23);
    b.authenticate();
    b.device.onCommand(listCommand(0, 10));
    for (int i = 0; i < 5; ++i) b.device.pump([](const std::string&) { return true; });
    b.device.onDisconnect();
    TEST_ASSERT_FALSE(b.device.pump([](const std::string&) { return true; }));
    TEST_ASSERT_EQUAL(3, b.queue.size());
    b.device.onConnect(kNonce);
    b.run(listCommand(0, 10));
    TEST_ASSERT_EQUAL(kAuthRequired, b.status());
}

void test_malformed_commands_are_rejected() {
    Bench b(1);
    b.authenticate();
    for (const std::string& bad : {std::string("\x02", 1), std::string("\x05\x01", 2), std::string("\x7f", 1)}) {
        b.run(bad);
        TEST_ASSERT_EQUAL(kBadCommand, b.status());
    }
    b.run("");
    TEST_ASSERT_EQUAL(0, b.frames.size());
    TEST_ASSERT_EQUAL(1, b.queue.size());
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_crypto_matches_published_vectors);
    RUN_TEST(test_commands_require_authentication);
    RUN_TEST(test_proof_cannot_be_replayed_in_the_next_connection);
    RUN_TEST(test_unprovisioned_key_never_authenticates);
    RUN_TEST(test_records_are_chunked_and_verifiable_for_every_mtu);
    RUN_TEST(test_listing_is_paged_with_a_cursor);
    RUN_TEST(test_received_keeps_the_record_and_confirm_deletes_it);
    RUN_TEST(test_confirm_for_a_reused_key_does_not_delete_a_new_record);
    RUN_TEST(test_records_without_time_are_reported_not_sent);
    RUN_TEST(test_full_transport_buffer_does_not_lose_frames);
    RUN_TEST(test_disconnect_during_transfer_keeps_queue_and_requires_new_auth);
    RUN_TEST(test_malformed_commands_are_rejected);
    return UNITY_END();
}
