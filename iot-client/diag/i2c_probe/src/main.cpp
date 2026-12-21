// Isolated I2C / BH1750 diagnostic (Laboratory work No. 4).
//
// Tests the I2C wiring used by the main firmware (SDA=GPIO17, SCL=GPIO16):
//   1. passive line test on GPIO17/GPIO16 (INPUT, INPUT_PULLUP, INPUT_PULLDOWN; hints only),
//   2. full address scan 0x01..0x7E + BH1750 probe at 0x23 and 0x5C, configured order,
//   3. the same scan + probe with SDA/SCL swapped (SDA=GPIO16, SCL=GPIO17),
//   4. a summary.
// Only Serial and Wire are initialised. Press 'r' in the serial monitor to repeat.
//
// Swapping SDA and SCL in software is electrically safe: both I2C lines are
// open-drain, the ESP32 never drives them HIGH.

#include <Arduino.h>
#include <BH1750.h>
#include <Wire.h>
#include <driver/gpio.h>

namespace {

constexpr int kConfiguredSda = 17;  // pins::kI2cSda in iot-client/include/config.h
constexpr int kConfiguredScl = 16;  // pins::kI2cScl
constexpr uint32_t kI2cFrequencyHz = 100000;
constexpr uint8_t kBhAddrLow = 0x23;   // ADDR pin LOW / floating (module pull-down)
constexpr uint8_t kBhAddrHigh = 0x5C;  // ADDR pin HIGH

struct ScanResult {
    uint8_t found = 0;
    uint8_t firstAddress = 0;
    uint16_t codeCount[6] = {0, 0, 0, 0, 0, 0};  // Wire.endTransmission() result codes
    bool beginOk = false;
};

struct OrderResult {
    ScanResult scan;
    bool bhAt23 = false;
    bool bhAt5C = false;
};

const char* codeName(uint8_t code) {
    switch (code) {
        case 0: return "ACK";
        case 1: return "data too long";
        case 2: return "NACK on address";
        case 3: return "NACK on data";
        case 5: return "timeout (bus busy / line held low)";
        default: return "other error";
    }
}

void printManualHardwareCheck() {
    Serial.println("[HW] Chip information (for the record only):");
    Serial.printf("[HW]   model=%s revision=%d cores=%d flash=%u MB\n", ESP.getChipModel(), ESP.getChipRevision(),
                  ESP.getChipCores(), static_cast<unsigned>(ESP.getFlashChipSize() / (1024 * 1024)));
    Serial.println("[HW] LIMITATION: this information CANNOT tell ESP32-WROOM-32 from ESP32-WROVER.");
    Serial.println("[HW]   Both modules contain the same ESP32 chip; this build does not enable PSRAM,");
    Serial.println("[HW]   so PSRAM is not probed. MANUAL CHECK REQUIRED: read the text on the metal");
    Serial.println("[HW]   shield of the module. 'WROOM-32' -> GPIO16/17 are free;");
    Serial.println("[HW]   'WROVER' -> GPIO16/17 are wired to PSRAM and cannot be used for I2C.");
}

// ---------------------------------------------------------------------------
// Passive GPIO line test (no I2C, no outputs).
//
// The pin is only ever configured as an INPUT (with internal pull-up, internal
// pull-down or no pull). It is NEVER driven HIGH or LOW as an output, so it is
// safe with the BH1750 connected. Each mode is sampled kLineSamples times.
//
// What it CAN show (hints): whether something outside the chip pulls the line
// up (a HIGH level that survives the internal ~45 kOhm pull-down) or holds it
// low (a LOW level that survives the internal pull-up).
// What it CANNOT show: that the wire reaches the BH1750 chip, that the chip is
// powered, or that the contact is good enough for 100 kHz signalling. The
// internal resistors are weak and not precise (roughly 30-80 kOhm), modules
// differ (some GY-302 variants have no pull-ups), and a floating INPUT keeps
// whatever charge it had, so its level alone means nothing.
// ---------------------------------------------------------------------------
constexpr int kLineSamples = 32;
constexpr uint32_t kLineSettleMs = 10;  // >> RC time of 45 kOhm x ~100 pF (~5 us)

enum class LineVerdict { ExternalPullUp, NoExternalPull, HeldLow, Unstable };

struct LineReading {
    uint8_t pullUpHigh = 0;         // HIGH samples with INPUT_PULLUP
    uint8_t floatAfterUpHigh = 0;   // HIGH samples with INPUT, right after the pull-up phase
    uint8_t pullDownHigh = 0;       // HIGH samples with INPUT_PULLDOWN
    uint8_t floatAfterDownHigh = 0; // HIGH samples with INPUT, right after the pull-down phase
    LineVerdict verdict = LineVerdict::Unstable;
};

LineReading lineSdaResult;  // kept for the summary
LineReading lineSclResult;

bool allHigh(uint8_t n) { return n == kLineSamples; }
bool allLow(uint8_t n) { return n == 0; }

uint8_t sampleHigh(int pin, uint8_t mode) {
    pinMode(pin, mode);
    delay(kLineSettleMs);
    uint8_t high = 0;
    for (int i = 0; i < kLineSamples; ++i) {
        high += digitalRead(pin) ? 1 : 0;
        delayMicroseconds(250);
    }
    return high;
}

LineReading measureLine(int pin) {
    // Detach the pin from any peripheral left by a previous I2C session
    // (Wire.end() does not release the GPIO matrix). gpio_reset_pin() only
    // selects the plain GPIO function as an input; it does not drive the pin.
    gpio_reset_pin(static_cast<gpio_num_t>(pin));

    LineReading r;
    r.pullUpHigh = sampleHigh(pin, INPUT_PULLUP);
    r.floatAfterUpHigh = sampleHigh(pin, INPUT);
    r.pullDownHigh = sampleHigh(pin, INPUT_PULLDOWN);
    r.floatAfterDownHigh = sampleHigh(pin, INPUT);
    pinMode(pin, INPUT);

    const bool stable = (allHigh(r.pullUpHigh) || allLow(r.pullUpHigh)) &&
                        (allHigh(r.pullDownHigh) || allLow(r.pullDownHigh));
    if (!stable) {
        r.verdict = LineVerdict::Unstable;
    } else if (allLow(r.pullUpHigh)) {
        r.verdict = LineVerdict::HeldLow;
    } else if (allHigh(r.pullDownHigh)) {
        r.verdict = LineVerdict::ExternalPullUp;
    } else {
        r.verdict = LineVerdict::NoExternalPull;
    }
    return r;
}

const char* verdictText(LineVerdict v) {
    switch (v) {
        case LineVerdict::ExternalPullUp:
            return "external pull-up seen (consistent with a powered module pull-up on this line)";
        case LineVerdict::NoExternalPull:
            return "NO external pull seen (follows the internal resistor only)";
        case LineVerdict::HeldLow:
            return "line held LOW even with the internal pull-up (short to GND or something holding it)";
        default:
            return "UNSTABLE readings (noise, intermittent contact or a voltage near the threshold)";
    }
}

LineReading printLineTest(int pin, const char* role) {
    const LineReading r = measureLine(pin);
    Serial.printf("[LINE] GPIO%d (%s), HIGH samples out of %d:\n", pin, role, kLineSamples);
    Serial.printf("[LINE]   INPUT_PULLUP            : %2u/%d\n", r.pullUpHigh, kLineSamples);
    Serial.printf("[LINE]   INPUT (after pull-up)   : %2u/%d\n", r.floatAfterUpHigh, kLineSamples);
    Serial.printf("[LINE]   INPUT_PULLDOWN          : %2u/%d\n", r.pullDownHigh, kLineSamples);
    Serial.printf("[LINE]   INPUT (after pull-down) : %2u/%d\n", r.floatAfterDownHigh, kLineSamples);
    Serial.printf("[LINE]   HINT: %s\n", verdictText(r.verdict));
    return r;
}

void printLineLimitations() {
    Serial.println("[LINE] Limitations: pins are inputs only, never driven. Internal pulls are weak (~30-80 kOhm),");
    Serial.println("[LINE]   so these readings are HINTS: they cannot prove that a wire reaches the BH1750 chip,");
    Serial.println("[LINE]   that the chip is powered, or that a contact is good. Plain INPUT keeps the previous");
    Serial.println("[LINE]   charge; it is only informative when it differs from that previous state.");
}

void printLineComparison(const LineReading& sda, const LineReading& scl) {
    if (sda.verdict == LineVerdict::ExternalPullUp && scl.verdict == LineVerdict::NoExternalPull) {
        Serial.println("[LINE] COMPARISON: SDA sees an external pull-up, SCL does not. On a module with pull-ups");
        Serial.println("[LINE]   on both lines this points (hint, not proof) at the SCL path: G16 wire, breadboard row,");
        Serial.println("[LINE]   module SCL header pin / solder joint.");
    } else if (scl.verdict == LineVerdict::ExternalPullUp && sda.verdict == LineVerdict::NoExternalPull) {
        Serial.println("[LINE] COMPARISON: SCL sees an external pull-up, SDA does not. This points (hint, not proof)");
        Serial.println("[LINE]   at the SDA path: G17 wire, breadboard row, module SDA header pin / solder joint.");
    } else if (sda.verdict == LineVerdict::ExternalPullUp && scl.verdict == LineVerdict::ExternalPullUp) {
        Serial.println("[LINE] COMPARISON: both lines see an external pull-up (consistent with both wires reaching");
        Serial.println("[LINE]   a powered module's pull-up network).");
    } else if (sda.verdict == LineVerdict::NoExternalPull && scl.verdict == LineVerdict::NoExternalPull) {
        Serial.println("[LINE] COMPARISON: neither line sees an external pull-up (module unpowered, wires not");
        Serial.println("[LINE]   reaching it, or a module without pull-up resistors).");
    } else {
        Serial.println("[LINE] COMPARISON: mixed/unstable result - repeat with 'r' and compare.");
    }
}

ScanResult scanBus(int sda, int scl) {
    ScanResult result;
    Wire.end();  // harmless if the bus was not started
    result.beginOk = Wire.begin(sda, scl, kI2cFrequencyHz);
    if (!result.beginOk) {
        Serial.printf("[I2C] Wire.begin(SDA=%d, SCL=%d) FAILED\n", sda, scl);
        return result;
    }
    delay(10);
    for (uint8_t address = 0x01; address <= 0x7E; ++address) {
        Wire.beginTransmission(address);
        const uint8_t code = Wire.endTransmission();
        ++result.codeCount[code < 6 ? code : 4];
        if (code == 0) {
            if (result.found == 0) {
                result.firstAddress = address;
            }
            ++result.found;
            Serial.printf("[I2C]   ACK at 0x%02X%s\n", address,
                          address == kBhAddrLow    ? "  <- BH1750 (ADDR low)"
                          : address == kBhAddrHigh ? "  <- BH1750 (ADDR high)"
                                                   : "");
        }
    }
    Serial.printf("[I2C]   addresses scanned=126, ACK=%u, NACK on address(2)=%u, other(4)=%u, timeout(5)=%u\n",
                  result.found, result.codeCount[2], result.codeCount[4], result.codeCount[5]);
    if (result.codeCount[5] > 0) {
        Serial.println("[I2C]   NOTE: timeouts mean the bus did not return to idle (line held LOW?)");
    }
    return result;
}

bool probeBh1750(uint8_t address) {
    BH1750 meter(address);
    // Same call as SensorManager::initBh1750() in the main firmware.
    const bool ok = meter.begin(BH1750::CONTINUOUS_HIGH_RES_MODE, address, &Wire);
    Serial.printf("[BH1750] begin() at 0x%02X: %s\n", address, ok ? "OK" : "FAILED");
    if (!ok) {
        return false;
    }
    delay(200);  // a high-resolution conversion takes up to 180 ms
    for (int i = 1; i <= 3; ++i) {
        const float lux = meter.readLightLevel();
        Serial.printf("[BH1750]   reading %d: %.1f lx%s\n", i, lux, lux < 0 ? "  (read error)" : "");
        delay(200);
    }
    return true;
}

OrderResult testOrder(int sda, int scl, const char* label) {
    Serial.printf("\n--- %s order: SDA=GPIO%d, SCL=GPIO%d, %lu Hz ---\n", label, sda, scl,
                  static_cast<unsigned long>(kI2cFrequencyHz));
    OrderResult result;
    result.scan = scanBus(sda, scl);
    if (result.scan.beginOk) {
        result.bhAt23 = probeBh1750(kBhAddrLow);
        result.bhAt5C = probeBh1750(kBhAddrHigh);
    }
    return result;
}

void printSummary(const OrderResult& configured, const OrderResult& swapped) {
    Serial.println("\n===== SUMMARY =====");
    Serial.printf("Configured (SDA=17, SCL=16): devices=%u, BH1750 0x23=%s, 0x5C=%s\n", configured.scan.found,
                  configured.bhAt23 ? "YES" : "no", configured.bhAt5C ? "YES" : "no");
    Serial.printf("Swapped    (SDA=16, SCL=17): devices=%u, BH1750 0x23=%s, 0x5C=%s\n", swapped.scan.found,
                  swapped.bhAt23 ? "YES" : "no", swapped.bhAt5C ? "YES" : "no");

    const bool confOk = configured.bhAt23 || configured.bhAt5C;
    const bool swapOk = swapped.bhAt23 || swapped.bhAt5C;
    if (confOk && configured.bhAt23) {
        Serial.println("RESULT: BH1750 works on the configured pins at 0x23 (matches the firmware config).");
    } else if (confOk) {
        Serial.println("RESULT: BH1750 works on the configured pins but at 0x5C -> ADDR is pulled HIGH.");
    } else if (swapOk) {
        Serial.println("RESULT: BH1750 answers ONLY with swapped pins -> the SDA and SCL wires are crossed.");
    } else if (configured.scan.found > 0 || swapped.scan.found > 0) {
        Serial.println("RESULT: some I2C device answers, but not at a BH1750 address -> check the scan list.");
    } else if (configured.scan.codeCount[5] > 0 || swapped.scan.codeCount[5] > 0) {
        Serial.println("RESULT: no device, bus timeouts -> a line is probably held LOW (short / wrong pin).");
    } else {
        Serial.println("RESULT: no device in either order (only NACKs). Bus idles HIGH, nobody answers.");
        Serial.println("        Check: module header solder joints, breadboard rows, header pins RX2=16/TX2=17,");
        Serial.println("        3.0-3.3 V between VCC and GND measured AT THE MODULE, common GND, module type.");
    }
    Serial.printf("Line test (hints only): SDA/GPIO%d: %s\n", kConfiguredSda, verdictText(lineSdaResult.verdict));
    Serial.printf("                        SCL/GPIO%d: %s\n", kConfiguredScl, verdictText(lineSclResult.verdict));
    Serial.println("Line test results are hints only, not proof of a physical connection.");
    Serial.println("===== done - press 'r' to repeat =====");
}

void runDiagnostics() {
    Serial.println("\n\n===== I2C / BH1750 isolated diagnostics =====");
    printManualHardwareCheck();

    Serial.println("\n--- Passive line test (I2C not started, pins are inputs only) ---");
    Wire.end();
    printLineLimitations();
    lineSdaResult = printLineTest(kConfiguredSda, "configured SDA");
    lineSclResult = printLineTest(kConfiguredScl, "configured SCL");
    printLineComparison(lineSdaResult, lineSclResult);

    const OrderResult configured = testOrder(kConfiguredSda, kConfiguredScl, "CONFIGURED");
    const OrderResult swapped = testOrder(kConfiguredScl, kConfiguredSda, "SWAPPED");
    Wire.end();
    printSummary(configured, swapped);
}

}  // namespace

void setup() {
    Serial.begin(115200);
    delay(1500);  // time to open the serial monitor
    runDiagnostics();
}

void loop() {
    if (Serial.available() > 0) {
        const int c = Serial.read();
        if (c == 'r' || c == 'R') {
            runDiagnostics();
        }
    }
    delay(10);
}
