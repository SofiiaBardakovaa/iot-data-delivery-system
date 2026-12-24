package ua.nure.iotmule.core

import java.io.File
import java.io.IOException
import kotlinx.coroutines.channels.Channel

fun hex(bytes: ByteArray) = bytes.joinToString("") { "%02x".format(it) }
fun unhex(text: String) = text.chunked(2).map { it.toInt(16).toByte() }.toByteArray()

/**
 * Link to the ESP32 SIMULATOR: the C++ protocol code of the firmware compiled for the PC
 * (iot-client/sim/ble_peripheral). There is no radio here, so these tests check the protocol
 * and the synchronization logic, not real Bluetooth hardware.
 */
class SimulatedEsp32(val uid: String, val key: ByteArray, installId: Long = 0xBEEF, firstEpoch: Long = System.currentTimeMillis() / 1000 - 3600) : AutoCloseable {
    private val process = ProcessBuilder(path!!, uid, hex(key), installId.toString(), firstEpoch.toString()).redirectErrorStream(true).start()
    private val input = process.outputStream.bufferedWriter()
    private val output = process.inputStream.bufferedReader()

    fun command(text: String, onFrame: (ByteArray) -> Unit = {}): String {
        input.write(text + "\n"); input.flush()
        while (true) {
            val line = output.readLine() ?: error("simulator stopped")
            if (line.startsWith("N ")) onFrame(unhex(line.substring(2))) else if (line.startsWith(".")) return line.substring(1)
        }
    }
    fun measure(count: Int) = command("ADD $count")
    fun reboot() = command("REBOOT")
    val pending get() = command("PENDING").toInt()
    val pairing get() = Pairing(uid, key)

    /** @param transform decides what happens to every notification: change it, or return null to lose it. */
    fun connect(mtu: Int = 247, breakAfter: Int = Int.MAX_VALUE, transform: (Int, ByteArray) -> ByteArray? = { _, f -> f }): BleLink {
        command("CONNECT"); command("MTU $mtu")
        return object : BleLink {
            var count = 0
            override val frames = Channel<ByteArray>(Channel.UNLIMITED)
            override suspend fun readInfo() = command("INFO").toByteArray()
            override suspend fun write(command: ByteArray) {
                if (count >= breakAfter) throw IOException("link lost")
                command("W " + hex(command)) { frame ->
                    if (count++ < breakAfter) transform(count, frame)?.let { frames.trySend(it) }
                }
                if (count >= breakAfter) { command("DISCONNECT"); frames.close() }
            }
        }
    }
    fun disconnect() = command("DISCONNECT")
    override fun close() { process.destroy() }

    companion object {
        val path: String? = System.getenv("BLE_SIMULATOR")?.takeIf { it.isNotEmpty() && File(it).canExecute() } // File("") is the current directory since JDK 25
        val KEY = "0123456789abcdef".toByteArray()
    }
}

/** Server double with the outcomes of the real API: accepted, duplicate, rejected, and injected failures. */
class FakeApi : BackendApi {
    val stored = LinkedHashMap<String, String>()
    val acknowledged = mutableSetOf<String>()
    val sessions = mutableListOf<String>()
    val rejectUids = mutableSetOf<String>()
    /** Called before every step; may throw. */
    var fault: (step: String) -> Unit = {}
    /** Called after the messages were stored but before the client gets the answer. */
    var loseResponse: () -> Unit = {}
    var logins = 0

    override suspend fun login(username: String, password: String) { fault("login"); logins++ }
    override suspend fun createSession(deviceUid: String, clientIdentifier: String): String { fault("create"); sessions += "in_progress"; return "${sessions.size - 1}" }
    override suspend fun upload(sessionId: String, payloads: List<String>): List<UploadResult> {
        fault("upload")
        val results = payloads.map { payload ->
            val uid = Regex("\"message_uid\":\"([^\"]+)\"").find(payload)!!.groupValues[1]
            when {
                uid in rejectUids -> UploadResult(uid, "rejected", "invalid", null)
                stored.putIfAbsent(uid, payload) == null -> UploadResult(uid, "accepted", null, "id-$uid")
                else -> UploadResult(uid, "duplicate", null, "id-$uid")
            }
        }
        loseResponse()
        return results
    }
    override suspend fun acknowledge(telemetryId: String) { fault("ack"); acknowledged += telemetryId }
    override suspend fun completeSession(sessionId: String, status: String, error: String?) { fault("complete"); sessions[sessionId.toInt()] = status }
}
