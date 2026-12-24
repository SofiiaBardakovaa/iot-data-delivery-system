package ua.nure.iotmule.core

import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.security.MessageDigest
import java.util.zip.CRC32
import javax.crypto.Mac
import javax.crypto.spec.SecretKeySpec

/**
 * BLE Data Mule protocol v1, phone side. The device side is iot-client/lib/iot_core/src/mule_protocol.cpp;
 * the format is described in docs/lab5/BLE_PROTOCOL.md. All integers are little-endian.
 */
object MuleProtocol {
    const val VERSION = 1
    const val SERVICE_UUID = "5f6d0001-9a3b-4c57-8e21-7c4a1b90d2e6"
    const val INFO_UUID = "5f6d0002-9a3b-4c57-8e21-7c4a1b90d2e6"
    const val CONTROL_UUID = "5f6d0003-9a3b-4c57-8e21-7c4a1b90d2e6"
    const val DATA_UUID = "5f6d0004-9a3b-4c57-8e21-7c4a1b90d2e6"

    const val AUTH = 0x01
    const val LIST = 0x02
    const val RESEND = 0x03
    const val RECEIVED = 0x04
    const val CONFIRM = 0x05

    const val OK = 0
    const val AUTH_REQUIRED = 1
    const val NOT_FOUND = 3
    const val MISMATCH = 4

    fun sha256(data: ByteArray): ByteArray = MessageDigest.getInstance("SHA-256").digest(data)

    fun uidDigest(messageUid: String): ByteArray = sha256(messageUid.toByteArray()).copyOf(8)

    fun auth(key: ByteArray, nonce: ByteArray, deviceUid: String): ByteArray {
        val mac = Mac.getInstance("HmacSHA256").apply { init(SecretKeySpec(key, "HmacSHA256")) }
        val proof = mac.doFinal("iot-mule-v1".toByteArray() + nonce + deviceUid.toByteArray()).copyOf(16)
        return byteArrayOf(AUTH.toByte()) + proof
    }

    fun list(afterKey: Long, limit: Int): ByteArray = buffer(7).put(LIST.toByte()).putInt(afterKey.toInt()).putShort(limit.toShort()).array()

    fun resend(key: Long): ByteArray = buffer(5).put(RESEND.toByte()).putInt(key.toInt()).array()

    fun receipt(command: Int, key: Long, messageUid: String): ByteArray =
        buffer(13).put(command.toByte()).putInt(key.toInt()).put(uidDigest(messageUid)).array()

    private fun buffer(size: Int) = ByteBuffer.allocate(size).order(ByteOrder.LITTLE_ENDIAN)

    sealed interface Frame
    class Chunk(val key: Long, val index: Int, val count: Int, val data: ByteArray) : Frame
    data class ListEnd(val sent: Int, val remaining: Int, val lastKey: Long, val untimed: Int) : Frame
    data class Result(val command: Int, val status: Int, val key: Long) : Frame

    /** Returns null for a malformed or unknown frame. */
    fun parse(bytes: ByteArray): Frame? {
        if (bytes.isEmpty()) return null
        val b = ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN)
        fun u8() = b.get().toInt() and 0xFF
        fun u16() = b.short.toInt() and 0xFFFF
        fun u32() = b.int.toLong() and 0xFFFFFFFFL
        return when (u8()) {
            0x81 -> if (bytes.size <= 7) null else {
                val key = u32(); val index = u8(); val count = u8()
                if (index >= count) null else Chunk(key, index, count, bytes.copyOfRange(7, bytes.size))
            }
            0x82 -> if (bytes.size != 11) null else ListEnd(u16(), u16(), u32(), u16())
            0x83 -> if (bytes.size != 7) null else Result(u8(), u8(), u32())
            else -> null
        }
    }
}

/** Collects chunks of one record and releases it only when all parts are present and the CRC-32 matches. */
class Reassembler {
    private val parts = HashMap<Long, Array<ByteArray?>>()

    fun add(chunk: MuleProtocol.Chunk) {
        val slots = parts[chunk.key]?.takeIf { it.size == chunk.count } ?: arrayOfNulls<ByteArray>(chunk.count).also { parts[chunk.key] = it }
        slots[chunk.index] = chunk.data
    }

    /** Verified JSON text, or null when a part is missing or damaged. The parts are forgotten in both cases. */
    fun take(key: Long): String? {
        val slots = parts.remove(key) ?: return null
        if (slots.any { it == null }) return null
        val body = slots.fold(ByteArray(0)) { all, part -> all + part!! }
        if (body.size <= 4) return null
        val json = body.copyOf(body.size - 4)
        val expected = ByteBuffer.wrap(body, body.size - 4, 4).order(ByteOrder.LITTLE_ENDIAN).int.toLong() and 0xFFFFFFFFL
        return if (CRC32().apply { update(json) }.value == expected) String(json, Charsets.UTF_8) else null
    }

    fun keys(): List<Long> = parts.keys.sorted()
}

/** Contents of the QR label printed for a device: `iotmule:1:<device_uid>:<32 hex digits>`. */
class Pairing(val deviceUid: String, val key: ByteArray) {
    companion object {
        // device_uid itself may contain ':', therefore it is matched greedily up to the last separator.
        private val FORMAT = Regex("iotmule:1:([A-Za-z0-9._:-]{2,64}):([0-9a-fA-F]{32})")

        fun parse(text: String): Pairing? = FORMAT.matchEntire(text.trim())?.let { match ->
            Pairing(match.groupValues[1], match.groupValues[2].chunked(2).map { it.toInt(16).toByte() }.toByteArray())
        }
    }
}
