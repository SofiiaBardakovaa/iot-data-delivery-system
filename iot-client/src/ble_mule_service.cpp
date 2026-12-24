#ifdef IOT_ENABLE_BLE_MULE

#include "ble_mule_service.h"

#include <NimBLEDevice.h>
#include <Preferences.h>
#include <esp_system.h>

namespace {

constexpr uint16_t kPreferredMtu = 247;
constexpr size_t kMaxCommand = 32;

// GATT callbacks run in the NimBLE host task, while the message queue belongs to
// loop(). Callbacks therefore only copy events into this FreeRTOS queue.
enum class EventType : uint8_t { Connect, Disconnect, Mtu, Command };
struct Event {
    EventType type;
    uint8_t size;
    uint16_t value;
    uint8_t data[kMaxCommand];
};
QueueHandle_t events = nullptr;
NimBLECharacteristic* infoCharacteristic = nullptr;
NimBLECharacteristic* dataCharacteristic = nullptr;

void post(EventType type, uint16_t value = 0, const std::string& data = "") {
    Event event{};
    event.type = type;
    event.value = value;
    event.size = static_cast<uint8_t>(data.size());
    memcpy(event.data, data.data(), data.size());
    xQueueSend(events, &event, 0);
}

class ServerCallbacks : public NimBLEServerCallbacks {
    void onConnect(NimBLEServer*, ble_gap_conn_desc* desc) override {
        // Until loop() publishes a fresh nonce the phone must read an empty value, never the previous nonce.
        infoCharacteristic->setValue(std::string());
        post(EventType::Connect, desc->conn_handle);
    }
    void onDisconnect(NimBLEServer*) override { post(EventType::Disconnect); }
    void onMTUChange(uint16_t mtu, ble_gap_conn_desc*) override { post(EventType::Mtu, mtu); }
};

class ControlCallbacks : public NimBLECharacteristicCallbacks {
    void onWrite(NimBLECharacteristic* characteristic) override {
        const std::string value = characteristic->getValue();
        if (value.size() <= kMaxCommand) {
            post(EventType::Command, 0, value);
        }
    }
};

ServerCallbacks serverCallbacks;
ControlCallbacks controlCallbacks;

std::string randomBytes(size_t count) {
    std::string out(count, '\0');
    esp_fill_random(&out[0], count);
    return out;
}

}  // namespace

void BleMuleService::loadOrCreateKey() {
    // A separate namespace: `config reset` must not invalidate the printed QR label.
    Preferences prefs;
    if (!prefs.begin("iotble", false)) {
        Serial.println("[BLE] ERROR: cannot open NVS, authentication disabled");
        return;
    }
    key_.resize(iot::mule::kKeyBytes);
    if (prefs.getBytes("key", &key_[0], key_.size()) != key_.size()) {
        key_ = randomBytes(iot::mule::kKeyBytes);
        prefs.putBytes("key", key_.data(), key_.size());
        Serial.println("[BLE] New pairing key generated (use `ble pairing`)");
    }
    prefs.end();
}

void BleMuleService::begin() {
    events = xQueueCreate(16, sizeof(Event));
    activeUid_ = config_.get().deviceUid;

    // The controller is started first: hardware RNG then has a true entropy source.
    NimBLEDevice::init(activeUid_.substr(0, 26));
    NimBLEDevice::setMTU(kPreferredMtu);
    loadOrCreateKey();
    protocol_.configure(activeUid_, key_);

    NimBLEServer* server = NimBLEDevice::createServer();
    server->setCallbacks(&serverCallbacks, false);
    server->advertiseOnDisconnect(false);
    NimBLEService* service = server->createService(iot::mule::kServiceUuid);
    infoCharacteristic = service->createCharacteristic(iot::mule::kInfoUuid, NIMBLE_PROPERTY::READ);
    NimBLECharacteristic* control =
        service->createCharacteristic(iot::mule::kControlUuid, NIMBLE_PROPERTY::WRITE, kMaxCommand);
    control->setCallbacks(&controlCallbacks);
    dataCharacteristic = service->createCharacteristic(iot::mule::kDataUuid, NIMBLE_PROPERTY::NOTIFY);
    service->start();

    NimBLEAdvertising* advertising = NimBLEDevice::getAdvertising();
    advertising->addServiceUUID(iot::mule::kServiceUuid);
    advertising->setScanResponse(true);  // carries the device name
    ready_ = true;
    Serial.println("[BLE] Data Mule service ready, advertised while the network is unavailable");
}

void BleMuleService::updateAdvertising() {
    // The phone is needed only when Wi-Fi delivery is impossible.
    const bool wanted = !network_.isOnline() && !protocol_.connected();
    NimBLEAdvertising* advertising = NimBLEDevice::getAdvertising();
    if (wanted && !advertising->isAdvertising()) {
        advertising->start();
        Serial.println("[BLE] Advertising started");
    } else if (!wanted && advertising->isAdvertising()) {
        advertising->stop();
    }
}

void BleMuleService::loop() {
    if (!ready_) {
        return;
    }
    if (activeUid_ != config_.get().deviceUid && !protocol_.connected()) {
        activeUid_ = config_.get().deviceUid;
        protocol_.configure(activeUid_, key_);
    }

    Event event;
    while (xQueueReceive(events, &event, 0) == pdTRUE) {
        switch (event.type) {
            case EventType::Connect:
                protocol_.onConnect(randomBytes(iot::mule::kNonceBytes));
                infoCharacteristic->setValue(protocol_.info());
                Serial.println("[BLE] Phone connected");
                break;
            case EventType::Disconnect:
                Serial.printf("[BLE] Phone disconnected: sent=%lu received=%lu confirmed=%lu\n",
                              static_cast<unsigned long>(protocol_.stats().sentRecords),
                              static_cast<unsigned long>(protocol_.stats().receivedAcks),
                              static_cast<unsigned long>(protocol_.stats().confirmed));
                protocol_.onDisconnect();
                break;
            case EventType::Mtu:
                protocol_.setMaxFrame(event.value - 3);
                break;
            case EventType::Command:
                protocol_.onCommand(std::string(reinterpret_cast<const char*>(event.data), event.size));
                break;
        }
    }

    protocol_.pump([](const std::string& frame) {
        // notify() reports no result in NimBLE 1.4; the free-buffer check provides flow control.
        if (os_msys_num_free() < 4) {
            return false;
        }
        dataCharacteristic->notify(reinterpret_cast<const uint8_t*>(frame.data()), frame.size());
        return true;
    });
    updateAdvertising();
}

void BleMuleService::printStatus(Print& out) const {
    const iot::mule::Stats& s = protocol_.stats();
    out.printf("  BLE Data Mule   : %s, records sent=%lu, receipts=%lu, confirmed=%lu, auth failures=%lu\n",
               !ready_ ? "not started"
                       : protocol_.connected() ? (protocol_.authenticated() ? "phone authenticated" : "connected")
                                               : (network_.isOnline() ? "idle (Wi-Fi online)" : "advertising"),
               static_cast<unsigned long>(s.sentRecords), static_cast<unsigned long>(s.receivedAcks),
               static_cast<unsigned long>(s.confirmed), static_cast<unsigned long>(s.authFailures));
}

void BleMuleService::printPairing(Print& out) const {
    out.println("  Pairing text (anyone who has it can read and confirm buffered messages):");
    out.printf("  %s\n", iot::mule::pairingText(activeUid_, key_).c_str());
}

#endif  // IOT_ENABLE_BLE_MULE
