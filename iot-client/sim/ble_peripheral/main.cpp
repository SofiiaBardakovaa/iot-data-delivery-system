// SIMULATOR of the ESP32 side of the BLE Data Mule: the real protocol and queue code
// (lib/iot_core) with standard input/output instead of a radio and memory instead of
// LittleFS. Used by the automated tests of the Android synchronization core.
// It does NOT prove that a physical ESP32 and a phone work together.
//
// One text command per line; every command is answered by zero or more "N <hex>"
// notification lines followed by a line starting with "." :
//   ADD <n>          measure n records       CONNECT / DISCONNECT / REBOOT
//   MTU <bytes>      negotiated ATT_MTU      INFO            -> ".<info json>"
//   W <hex>          write to CONTROL        PENDING         -> ".<queue size>"
#include <cstdio>
#include <iostream>
#include <memory>
#include <string>

#include "memory_file_store.h"
#include "mule_protocol.h"
#include "sha256.h"

using namespace iot;

int main(int argc, char** argv) {
    if (argc != 5) {
        std::cerr << "usage: sim <device_uid> <key hex> <install id> <first epoch>\n";
        return 2;
    }
    const std::string uid = argv[1];
    std::string key;
    if (!fromHex(argv[2], key)) return 2;
    const uint32_t installId = static_cast<uint32_t>(std::stoul(argv[3]));
    int64_t epoch = std::stoll(argv[4]);

    MemoryFileStore flash;
    uint32_t boot = 0;
    uint32_t sequence = 0;
    uint32_t connections = 0;
    std::unique_ptr<MessageQueue> queue;
    std::unique_ptr<mule::Peripheral> device;
    auto start = [&]() {  // power-on: flash content survives, RAM does not
        ++boot;
        sequence = 0;
        queue.reset(new MessageQueue(flash, 500));
        queue->begin();
        device.reset(new mule::Peripheral(*queue));
        device->configure(uid, key);
    };
    start();

    std::string line;
    while (std::getline(std::cin, line)) {
        while (!line.empty() && line.back() == '\r') line.pop_back();
        std::string reply;
        if (line.rfind("ADD ", 0) == 0) {
            for (int n = std::stoi(line.substr(4)); n > 0; --n) {
                TelemetryRecord r;
                r.messageUid = buildMessageUid(uid, installId, boot, ++sequence);
                r.temperature = 21.0 + (sequence % 20) * 0.1;
                r.lightLevel = 100.0 + sequence;
                r.collectedAtEpoch = epoch;
                r.bootId = boot;
                epoch += 10;
                queue->enqueue(r);
            }
        } else if (line == "CONNECT") {
            // A counter is sufficient for tests; the firmware uses the hardware RNG.
            device->onConnect(sha256("nonce" + std::to_string(boot) + "/" + std::to_string(++connections)).substr(0, 16));
        } else if (line == "DISCONNECT") {
            device->onDisconnect();
        } else if (line == "REBOOT") {
            start();
        } else if (line.rfind("MTU ", 0) == 0) {
            device->setMaxFrame(std::stoul(line.substr(4)) - 3);
        } else if (line == "INFO") {
            reply = device->info();
        } else if (line == "PENDING") {
            reply = std::to_string(queue->size());
        } else if (line.rfind("W ", 0) == 0) {
            std::string data;
            if (fromHex(line.substr(2), data)) device->onCommand(data);
            while (device->pump([](const std::string& frame) {
                std::cout << "N " << toHex(frame) << '\n';
                return true;
            })) {
            }
        }
        std::cout << '.' << reply << std::endl;
    }
    return 0;
}
