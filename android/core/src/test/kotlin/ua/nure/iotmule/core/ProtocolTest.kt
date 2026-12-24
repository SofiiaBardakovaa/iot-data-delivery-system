package ua.nure.iotmule.core

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class ProtocolTest {
    private fun chunk(vararg data: Int, index: Int, count: Int) = MuleProtocol.Chunk(1, index, count, data.map(Int::toByte).toByteArray())
    // "{}" followed by its CRC-32, computed independently of the code under test.
    private val crc = java.util.zip.CRC32().apply { update("{}".toByteArray()) }.value.toInt()
    private val body = "{}".toByteArray() + byteArrayOf(crc.toByte(), (crc shr 8).toByte(), (crc shr 16).toByte(), (crc shr 24).toByte())

    @Test fun `record is released only when complete and undamaged`() {
        fun parts() = listOf(body.copyOfRange(0, 3), body.copyOfRange(3, 6)).mapIndexed { i, d -> MuleProtocol.Chunk(1, i, 2, d) }
        val complete = Reassembler().apply { parts().reversed().forEach(::add) } // order does not matter
        assertEquals("{}", complete.take(1))
        assertNull(Reassembler().apply { add(parts()[1]) }.take(1))
        val damaged = Reassembler().apply { add(parts()[0]); add(MuleProtocol.Chunk(1, 1, 2, parts()[1].data.also { it[0] = (it[0] + 1).toByte() })) }
        assertNull(damaged.take(1))
    }

    @Test fun `malformed frames are ignored`() {
        for (bad in listOf("", "81", "8101000000", "81010000000202ff", "820100", "83", "ff00")) assertNull(bad, MuleProtocol.parse(unhex(bad)))
        assertNull(Reassembler().apply { add(chunk(1, 2, index = 0, count = 1)) }.take(1))
    }

    @Test fun `commands are little endian`() {
        assertEquals("0204030201" + "1400", hex(MuleProtocol.list(0x01020304, 20)))
        assertEquals(13, MuleProtocol.receipt(MuleProtocol.CONFIRM, 7, "uid").size)
    }

    @Test fun `pairing label allows colons in device uid and rejects other codes`() {
        val key = "000102030405060708090a0b0c0d0e0f"
        val pairing = Pairing.parse(" iotmule:1:AA:BB:CC:$key\n")!!
        assertEquals("AA:BB:CC", pairing.deviceUid)
        assertArrayEquals(unhex(key), pairing.key)
        for (bad in listOf("https://example.test", "iotmule:2:NODE:$key", "iotmule:1:NODE:1234", "iotmule:1:$key",
            "", "iotmule:1::$key", "iotmule:1:NODE:${key}0", "iotmule:1:NODE:${key.dropLast(1)}g", "IOTMULE:1:NODE:$key", "iotmule:1:NO DE:$key")) assertNull(Pairing.parse(bad))
    }
}
