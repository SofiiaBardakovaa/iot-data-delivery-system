# Test environment for :core and the ESP32 BLE simulator (no Android SDK, no phone, no radio).
# Build from the repository root: docker build -f android/test.Dockerfile -t iot-mule-core-test .
FROM gradle:9.6-jdk21
USER root
RUN apt-get update && apt-get install -y --no-install-recommends g++ git && rm -rf /var/lib/apt/lists/*
RUN git clone --depth 1 --branch v7.2.0 https://github.com/bblanchon/ArduinoJson /opt/ArduinoJson
WORKDIR /work
COPY iot-client/lib/iot_core/src iot_core
COPY iot-client/sim/ble_peripheral/main.cpp sim.cpp
RUN g++ -std=gnu++17 -Wall -Wextra -Werror -O1 -Iiot_core -I/opt/ArduinoJson/src sim.cpp iot_core/*.cpp -o /usr/local/bin/ble-sim
ENV BLE_SIMULATOR=/usr/local/bin/ble-sim
WORKDIR /work/android
COPY android/settings.gradle.kts android/build.gradle.kts android/gradle.properties ./
COPY android/gradle/libs.versions.toml gradle/
COPY android/core core
RUN gradle -PcoreOnly --no-daemon --console=plain :core:testClasses
CMD ["gradle", "-PcoreOnly", "--no-daemon", "--console=plain", "--offline", ":core:test"]
