#include "serial_console.h"

#include "config.h"
#include "iso_time.h"
#include "serial_command.h"
#ifdef IOT_ENABLE_BLE_MULE
#include "ble_mule_service.h"
#endif

void SerialConsole::loop() {
    while (Serial.available() > 0) {
        const char c = static_cast<char>(Serial.read());
        if (c == '\r') {
            continue;
        }
        if (c == '\n') {
            String line = buffer_;
            buffer_ = "";
            line.trim();
            if (line.length() > 0) {
                execute(line);
            }
            continue;
        }
        if (buffer_.length() < 256) {
            buffer_ += c;
        }
    }
}

void SerialConsole::printHelp() {
    Serial.println(F("\nCommands:"));
    Serial.println(F("  help                         this list"));
    Serial.println(F("  status                       device, sensors, network, queue, delivery"));
    Serial.println(F("  sensors                      read sensors now (not stored)"));
    Serial.println(F("  queue                        local Store-and-Forward queue"));
    Serial.println(F("  sync                         skip the current retry pause and send now"));
    Serial.println(F("  config show                  current configuration (secrets masked)"));
    Serial.println(F("  config set <key> <value>     change a value in RAM (see keys in `config show`)"));
    Serial.println(F("  config validate              check configuration"));
    Serial.println(F("  config save                  validate and store in NVS, apply network settings"));
    Serial.println(F("  config discard               reload values stored in NVS"));
    Serial.println(F("  config reset                 restore factory defaults (secrets.h) and reboot"));
    Serial.println(F("  diag switch on|off           stream raw GPIO4 level every 250 ms"));
    Serial.println(F("  sim sensor none|temp|light|both   simulate sensor failure (test scenario 6)"));
#ifdef IOT_ENABLE_BLE_MULE
    Serial.println(F("  ble                          BLE Data Mule status"));
    Serial.println(F("  ble pairing                  show the pairing text for the QR label (secret!)"));
#endif
    Serial.println(F("  reboot                       restart ESP32 (queue is kept on LittleFS)"));
}

void SerialConsole::printStatus() {
    const SensorStats& s = sensors_.stats();
    Serial.println(F("\n========== IoT client status =========="));
    device_.printHealth(Serial);
    Serial.printf("  device_uid      : %s\n", config_.get().deviceUid.c_str());
    Serial.printf("  config          : %s (%s)\n", config_.isValid() ? "valid" : "INVALID",
                  config_.loadedFromNvs() ? "NVS" : "factory defaults");
    Serial.printf("  sensors         : DHT22 %s, BH1750 %s, simulated fault=%d\n",
                  sensors_.dhtResponding() ? "OK" : "no data", sensors_.bh1750Ready() ? "OK" : "NOT READY",
                  static_cast<int>(sensors_.simulatedFault()));
    Serial.printf("  measurements    : samples=%lu valid=%lu tempErr=%lu lightErr=%lu\n",
                  static_cast<unsigned long>(s.samples), static_cast<unsigned long>(s.validSamples),
                  static_cast<unsigned long>(s.temperatureErrors), static_cast<unsigned long>(s.lightErrors));
    Serial.printf("  stored          : enqueued=%lu skippedInvalid=%lu queueFull=%lu ioErrors=%lu\n",
                  static_cast<unsigned long>(measurement_.enqueued),
                  static_cast<unsigned long>(measurement_.skippedInvalid),
                  static_cast<unsigned long>(measurement_.queueFull),
                  static_cast<unsigned long>(measurement_.storageErrors));
    network_.printStatus(Serial);
    storage_.printInfo(Serial);
    delivery_.printStatus(Serial);
    Serial.println(F("======================================="));
}

void SerialConsole::printQueue() {
    iot::MessageQueue& q = storage_.queue();
    storage_.printInfo(Serial);
    iot::TelemetryRecord oldest;
    uint32_t key = 0;
    if (q.peekOldest(oldest, key)) {
        Serial.printf("  oldest          : #%lu %s T=%.2f C L=%.2f lx collected=%s attempts=%lu\n",
                      static_cast<unsigned long>(key), oldest.messageUid.c_str(), oldest.temperature,
                      oldest.lightLevel,
                      oldest.collectedAtEpoch ? iot::formatIso8601Utc(oldest.collectedAtEpoch).c_str()
                                              : "unknown (before NTP)",
                      static_cast<unsigned long>(oldest.failedAttempts));
    }
}

void SerialConsole::printSensorsNow() {
    const SensorSample s = sensors_.read();
    Serial.printf("[SENSOR] T=%.2f C (%s), L=%.2f lx (%s) -> %s\n", s.temperatureC,
                  iot::readingStatusName(s.temperatureStatus), s.lightLux, iot::readingStatusName(s.lightStatus),
                  s.valid ? "VALID" : "INVALID");
}

void SerialConsole::handleConfig(const String& args) {
    if (args == "show") {
        Serial.println(F("Configuration (RAM):"));
        for (const auto& key : iot::configKeys()) {
            Serial.printf("  %-20s = %s\n", key.c_str(), iot::getConfigField(config_.get(), key, true).c_str());
        }
        return;
    }
    if (args == "validate") {
        const auto errors = config_.errors();
        if (errors.empty()) {
            Serial.println(F("[CONFIG] valid"));
        }
        for (const auto& e : errors) {
            Serial.printf("[CONFIG] error: %s\n", e.c_str());
        }
        return;
    }
    if (args == "save") {
        std::vector<std::string> errors;
        if (config_.save(errors)) {
            Serial.println(F("[CONFIG] saved to NVS, applying network/identity settings"));
            storage_.queue().setCapacity(config_.get().maxQueueSize);
            api_.invalidateToken();
            network_.applyConfig();
        } else {
            for (const auto& e : errors) {
                Serial.printf("[CONFIG] not saved: %s\n", e.c_str());
            }
        }
        return;
    }
    if (args == "discard") {
        config_.reload();
        Serial.println(F("[CONFIG] unsaved changes discarded"));
        return;
    }
    if (args == "reset") {
        config_.resetToDefaults();
        device_.reboot("configuration reset to factory defaults");
    }
    std::string key;
    std::string value;
    if (iot::parseConfigSet(args.c_str(), key, value)) {
        std::string error;
        if (iot::setConfigField(config_.edit(), key, value, error)) {
            Serial.printf("[CONFIG] %s = %s (not saved yet, use `config save`)\n", key.c_str(),
                          iot::getConfigField(config_.get(), key, true).c_str());
        } else {
            Serial.printf("[CONFIG] error: %s\n", error.c_str());
        }
        return;
    }
    Serial.println(F("usage: config show|set <key> <value>|validate|save|discard|reset"));
}

void SerialConsole::execute(String line) {
    Serial.printf("> %s\n", iot::redactCommandForEcho(line.c_str()).c_str());
    if (line == "help" || line == "?") {
        printHelp();
    } else if (line == "status") {
        printStatus();
    } else if (line == "sensors") {
        printSensorsNow();
    } else if (line == "queue") {
        printQueue();
    } else if (line == "sync") {
        delivery_.requestImmediateAttempt();
        Serial.println(F("[DELIVERY] immediate attempt requested"));
    } else if (line.startsWith("config")) {
        String args = line.substring(6);
        args.trim();
        handleConfig(args);
    } else if (line == "diag switch on" || line == "diag switch") {
        network_.setSwitchDiagnostics(true);
        Serial.println(F("[DIAG] switch diagnostics ON (toggle the switch through all 3 positions)"));
    } else if (line == "diag switch off") {
        network_.setSwitchDiagnostics(false);
        Serial.println(F("[DIAG] switch diagnostics OFF"));
    } else if (line.startsWith("sim sensor ")) {
        const String mode = line.substring(11);
        SensorFault fault = SensorFault::None;
        if (mode == "temp") fault = SensorFault::Temperature;
        else if (mode == "light") fault = SensorFault::Light;
        else if (mode == "both") fault = SensorFault::Both;
        sensors_.setSimulatedFault(fault);
        Serial.printf("[SIM] simulated sensor fault: %s\n", mode.c_str());
#ifdef IOT_ENABLE_BLE_MULE
    } else if (line == "ble" && ble_ != nullptr) {
        ble_->printStatus(Serial);
    } else if (line == "ble pairing" && ble_ != nullptr) {
        ble_->printPairing(Serial);
#endif
    } else if (line == "reboot") {
        device_.reboot("requested from serial console");
    } else {
        Serial.println(F("unknown command, type `help`"));
    }
}
