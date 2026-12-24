package ua.nure.iotmule.core

import java.io.IOException
import kotlinx.coroutines.channels.ReceiveChannel
import kotlinx.coroutines.delay
import kotlinx.coroutines.withTimeoutOrNull
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

/** An open connection to the GATT service. Every method throws [IOException] when the link is lost. */
interface BleLink {
    /** Notifications of the DATA characteristic in arrival order; closed when the link is lost. */
    val frames: ReceiveChannel<ByteArray>
    suspend fun readInfo(): ByteArray
    suspend fun write(command: ByteArray)
}

class WrongDeviceException(message: String) : IOException(message)
class AuthenticationException : IOException("The device rejected the key. Scan the current QR code.")

data class CollectReport(
    val newMessages: Int,
    val alreadyStored: Int,
    val confirmedToDevice: Int,
    val damaged: Int,
    /** Records without a known collection time: the ESP32 keeps them until it obtains NTP time. */
    val untimed: Int,
)

/** Steps 1-7 of the Data Mule workflow: identify, authenticate, copy the buffer, confirm receipts. */
class DeviceCollector(
    private val store: MessageStore,
    private val frameTimeoutMs: Long = 5_000,
    private val pageSize: Int = 20,
    private val maxResends: Int = 3,
) {
    suspend fun collect(link: BleLink, pairing: Pairing, onProgress: (Int) -> Unit = {}): CollectReport {
        authenticate(link, pairing)
        val confirmed = confirmStoredOnServer(link, pairing.deviceUid)

        var new = 0; var known = 0; var damaged = 0; var untimed = 0
        var cursor = 0L
        while (true) {
            link.write(MuleProtocol.list(cursor, pageSize))
            val reassembler = Reassembler()
            val end = receiveUntil<MuleProtocol.ListEnd>(link) { reassembler.add(it) }
            for (key in reassembler.keys()) {
                val json = reassembler.take(key) ?: resend(link, key)
                val uid = json?.let(::messageUid)
                if (json == null || uid == null) {
                    damaged++ // the ESP32 still owns the record; it is offered again on the next visit
                    continue
                }
                // The receipt is sent only after the message is in persistent storage.
                if (store.insertIfAbsent(StoredMessage(uid, pairing.deviceUid, key, json))) new++ else known++
                request(link, MuleProtocol.receipt(MuleProtocol.RECEIVED, key, uid), MuleProtocol.RECEIVED)
                onProgress(new + known)
            }
            untimed += end.untimed
            if (end.remaining == 0 || end.lastKey <= cursor) break
            cursor = end.lastKey
        }
        return CollectReport(new, known, confirmed, damaged, untimed)
    }

    private suspend fun authenticate(link: BleLink, pairing: Pairing) {
        // The device publishes a fresh nonce shortly after connecting; until then the value is empty.
        var info = ByteArray(0)
        for (attempt in 1..20) {
            info = link.readInfo()
            if (info.isNotEmpty()) break
            delay(250)
        }
        if (info.isEmpty()) throw IOException("The device did not answer the identification request.")
        val fields = Json.parseToJsonElement(String(info)).jsonObject
        val uid = fields.getValue("uid").jsonPrimitive.content
        val version = fields.getValue("proto").jsonPrimitive.int
        if (uid != pairing.deviceUid) throw WrongDeviceException("Connected to “$uid”, but the QR code belongs to “${pairing.deviceUid}”.")
        if (version != MuleProtocol.VERSION) throw WrongDeviceException("Unsupported protocol version: $version.")
        val nonce = fields.getValue("nonce").jsonPrimitive.content.chunked(2).map { it.toInt(16).toByte() }.toByteArray()
        val result = request(link, MuleProtocol.auth(pairing.key, nonce, uid), MuleProtocol.AUTH)
        if (result.status != MuleProtocol.OK) throw AuthenticationException()
    }

    /** Lets the ESP32 delete records that the server has stored since the previous visit. */
    suspend fun confirmStoredOnServer(link: BleLink, deviceUid: String): Int {
        var confirmed = 0
        for (message in store.awaitingDeviceConfirmation(deviceUid)) {
            val result = request(link, MuleProtocol.receipt(MuleProtocol.CONFIRM, message.deviceKey, message.messageUid), MuleProtocol.CONFIRM)
            when (result.status) {
                MuleProtocol.OK -> confirmed++
                // The record is no longer in the queue (delivered over Wi-Fi or confirmed before).
                MuleProtocol.NOT_FOUND, MuleProtocol.MISMATCH -> Unit
                else -> continue // for example a flash error: try again on the next visit
            }
            store.markConfirmedToDevice(message.messageUid)
        }
        return confirmed
    }

    private suspend fun resend(link: BleLink, key: Long): String? {
        repeat(maxResends) {
            link.write(MuleProtocol.resend(key))
            val reassembler = Reassembler()
            while (true) {
                val frame = nextFrame(link) ?: break // a lost chunk: ask for the whole record again
                if (frame is MuleProtocol.Result && frame.command == MuleProtocol.RESEND) return null // no longer available
                if (frame !is MuleProtocol.Chunk || frame.key != key) continue
                reassembler.add(frame)
                if (frame.index == frame.count - 1) break
            }
            reassembler.take(key)?.let { return it }
        }
        return null
    }

    private suspend fun request(link: BleLink, command: ByteArray, code: Int): MuleProtocol.Result {
        link.write(command)
        while (true) {
            val frame = nextFrame(link) ?: throw IOException("The device did not confirm the command in time.")
            if (frame is MuleProtocol.Result && frame.command == code) return frame
        }
    }

    private suspend inline fun <reified T : MuleProtocol.Frame> receiveUntil(link: BleLink, onChunk: (MuleProtocol.Chunk) -> Unit): T {
        while (true) {
            when (val frame = nextFrame(link) ?: throw IOException("Transfer interrupted: the device is not responding.")) {
                is T -> return frame
                is MuleProtocol.Chunk -> onChunk(frame)
                else -> Unit
            }
        }
    }

    /** Next valid frame, or null after a timeout. A closed channel means a lost link. */
    private suspend fun nextFrame(link: BleLink): MuleProtocol.Frame? = withTimeoutOrNull(frameTimeoutMs) {
        var frame: MuleProtocol.Frame? = null
        while (frame == null) {
            val received = link.frames.receiveCatching()
            val bytes = received.getOrNull() ?: throw IOException("BLE connection lost.", received.exceptionOrNull())
            frame = MuleProtocol.parse(bytes)
        }
        frame
    }

    private fun messageUid(json: String): String? =
        runCatching { Json.parseToJsonElement(json).jsonObject.getValue("message_uid").jsonPrimitive.content }.getOrNull()
}
