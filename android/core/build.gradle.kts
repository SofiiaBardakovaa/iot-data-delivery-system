import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    alias(libs.plugins.kotlin.jvm)
}

java {
    sourceCompatibility = JavaVersion.VERSION_17
    targetCompatibility = JavaVersion.VERSION_17
}
kotlin { compilerOptions { jvmTarget = JvmTarget.JVM_17 } }

dependencies {
    api(libs.coroutines.core)
    implementation(libs.serialization.json)
    testImplementation(libs.junit)
    testImplementation(libs.coroutines.test)
}

tasks.test {
    // Path to the compiled ESP32 simulator (iot-client/sim/ble_peripheral); without it those tests are skipped.
    environment("BLE_SIMULATOR", System.getenv("BLE_SIMULATOR") ?: "")
    listOf("E2E_API_URL", "E2E_USERNAME", "E2E_PASSWORD", "E2E_DEVICE_UID").forEach { name ->
        System.getenv(name)?.let { environment(name, it) }
    }
    outputs.upToDateWhen { false }
    testLogging { events("passed", "skipped", "failed"); showStandardStreams = true }
}
