// SHA-256, HMAC-SHA-256 (RFC 6234 / RFC 2104) and CRC-32 used by the BLE Data Mule protocol.
// Kept dependency-free so the same code runs on the ESP32 and in host-side tests.
#pragma once

#include <cstdint>
#include <string>

namespace iot {

std::string sha256(const std::string& data);                              // 32 raw bytes
std::string hmacSha256(const std::string& key, const std::string& data);  // 32 raw bytes
uint32_t crc32(const std::string& data);                                  // IEEE 802.3 (zlib)
bool constantTimeEquals(const std::string& a, const std::string& b);

std::string toHex(const std::string& bytes);
bool fromHex(const std::string& hex, std::string& out);

}  // namespace iot
