#include "device_manager.h"

#include <Preferences.h>
#include <esp_system.h>
#include <esp_timer.h>
#include <sys/time.h>

#include "config.h"

namespace {
// Separate from the configuration namespace: `config reset` must NOT reset
// the boot counter / install id, otherwise message UIDs could repeat.
constexpr const char* kSysNamespace = "iotsys";

const char* describeReset(esp_reset_reason_t reason) {
    switch (reason) {
        case ESP_RST_POWERON: return "power-on";
        case ESP_RST_SW: return "software restart";
        case ESP_RST_PANIC: return "panic/exception";
        case ESP_RST_INT_WDT: return "interrupt watchdog";
        case ESP_RST_TASK_WDT: return "task watchdog";
        case ESP_RST_WDT: return "other watchdog";
        case ESP_RST_BROWNOUT: return "brownout";
        case ESP_RST_DEEPSLEEP: return "deep sleep wake";
        case ESP_RST_EXT: return "external reset (EN button)";
        default: return "unknown";
    }
}
}  // namespace

void DeviceManager::begin() {
    resetReason_ = describeReset(esp_reset_reason());

    Preferences prefs;
    if (!prefs.begin(kSysNamespace, false)) {
        Serial.println("[DEVICE] ERROR: cannot open NVS; using volatile identifiers");
        installId_ = esp_random();
        bootId_ = 1;
        return;
    }
    installId_ = prefs.getUInt("install_id", 0);
    if (installId_ == 0) {
        // First boot after a full flash erase. esp_random() is seeded by
        // hardware entropy; 0 is reserved as "not set".
        do {
            installId_ = esp_random();
        } while (installId_ == 0);
        prefs.putUInt("install_id", installId_);
    }
    bootId_ = prefs.getUInt("boot_count", 0) + 1;
    prefs.putUInt("boot_count", bootId_);
    prefs.end();
}

uint32_t DeviceManager::uptimeSec() {
    // 64-bit microsecond timer: no 49-day overflow like millis().
    return static_cast<uint32_t>(esp_timer_get_time() / 1000000LL);
}

int64_t DeviceManager::nowEpoch() {
    struct timeval tv;
    gettimeofday(&tv, nullptr);
    return static_cast<int64_t>(tv.tv_sec);
}

void DeviceManager::printHealth(Print& out) const {
    out.printf("  firmware        : %s\n", kFirmwareVersion);
    out.printf("  chip            : %s rev %d, %d cores, %lu MHz\n", ESP.getChipModel(), ESP.getChipRevision(),
               ESP.getChipCores(), static_cast<unsigned long>(ESP.getCpuFreqMHz()));
    out.printf("  boot #          : %lu (reset reason: %s)\n", static_cast<unsigned long>(bootId_), resetReason_);
    out.printf("  install id      : %08lx\n", static_cast<unsigned long>(installId_));
    out.printf("  uptime          : %lu s\n", static_cast<unsigned long>(uptimeSec()));
    out.printf("  free heap       : %lu B (min %lu B)\n", static_cast<unsigned long>(ESP.getFreeHeap()),
               static_cast<unsigned long>(ESP.getMinFreeHeap()));
}

void DeviceManager::reboot(const char* reason) {
    Serial.printf("[DEVICE] Rebooting: %s\n", reason);
    Serial.flush();
    delay(200);
    ESP.restart();
    while (true) {
    }
}
