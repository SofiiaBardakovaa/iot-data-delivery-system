package ua.nure.iotmule.core

import java.io.IOException
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeNotNull
import org.junit.Before
import org.junit.Test

/** SIMULATION: Kotlin client against the firmware's C++ protocol code, without a radio. */
class SimulatedDeviceTest {
    private val store = InMemoryMessageStore()
    private val api = FakeApi()
    private val collector = DeviceCollector(store, frameTimeoutMs = 200)
    private val engine = SyncEngine(store, api, "test-phone")

    @Before fun simulatorIsBuilt() = assumeNotNull(SimulatedEsp32.path)
    private fun esp32() = SimulatedEsp32("ESP32-SIM", SimulatedEsp32.KEY)

    @Test fun `complete workflow deletes from ESP32 only after server confirmation`() = runTest {
        esp32().use { node ->
            node.measure(45) // more than two pages
            assertEquals(CollectReport(45, 0, 0, 0, 0), collector.collect(node.connect(), node.pairing))
            node.disconnect()
            assertEquals("custody stays with the ESP32", 45, node.pending)

            engine.synchronize("u", "p")
            assertEquals(45, api.stored.size)
            assertEquals(45, node.pending)

            node.measure(2)
            assertEquals(CollectReport(2, 0, 45, 0, 0), collector.collect(node.connect(), node.pairing))
            assertEquals(2, node.pending)
        }
    }

    @Test fun `works with the smallest and the largest MTU`() = runTest {
        for (mtu in listOf(23, 185, 517)) esp32().use { node ->
            node.measure(3)
            val report = DeviceCollector(InMemoryMessageStore(), frameTimeoutMs = 200).collect(node.connect(mtu), node.pairing)
            assertEquals("mtu $mtu", 3, report.newMessages)
        }
    }

    @Test fun `lost and damaged packets are requested again`() = runTest {
        esp32().use { node ->
            node.measure(10)
            val link = node.connect(mtu = 64) { n, frame ->
                val isChunk = frame[0] == 0x81.toByte()
                when {
                    isChunk && n % 17 == 0 -> null
                    isChunk && n % 23 == 0 -> frame.copyOf().also { it[it.size - 1] = (it[it.size - 1] + 1).toByte() }
                    else -> frame
                }
            }
            val report = collector.collect(link, node.pairing)
            assertEquals(10, report.newMessages)
            assertEquals(0, report.damaged)
        }
    }

    @Test fun `interrupted connection loses nothing and is resumed without duplicates`() = runTest {
        esp32().use { node ->
            node.measure(30)
            assertThrows(IOException::class.java) { kotlinx.coroutines.runBlocking { collector.collect(node.connect(breakAfter = 60), node.pairing) } }
            val partial = store.all.size
            assertTrue("$partial messages before the break", partial in 1..29)
            assertEquals(30, node.pending)
            val report = collector.collect(node.connect(), node.pairing)
            assertEquals(30 - partial, report.newMessages)
            assertEquals(partial, report.alreadyStored)
            assertEquals(30, store.all.map { it.messageUid }.toSet().size)
        }
    }

    @Test fun `queue survives ESP32 reboot between visits`() = runTest {
        esp32().use { node ->
            node.measure(5)
            collector.collect(node.connect(), node.pairing)
            engine.synchronize("u", "p")
            node.reboot(); node.measure(1)
            assertEquals(CollectReport(1, 0, 5, 0, 0), collector.collect(node.connect(), node.pairing))
            assertEquals(1, node.pending)
        }
    }

    @Test fun `wrong key and wrong device are refused`() = runTest {
        esp32().use { node ->
            node.measure(1)
            for ((pairing, type) in listOf(
                Pairing(node.uid, "wrong-key-000000".toByteArray()) to AuthenticationException::class.java,
                Pairing("ESP32-OTHER", node.key) to WrongDeviceException::class.java,
            )) {
                assertThrows(type) { kotlinx.coroutines.runBlocking { collector.collect(node.connect(), pairing) } }
                node.disconnect()
            }
            assertEquals(0, store.all.size)
            assertEquals(1, node.pending)
        }
    }

    /** Runs only when E2E_* variables point to a running stack: simulated radio, REAL backend and PostgreSQL. */
    @Test fun `end to end with the real backend`() = runTest {
        val url = System.getenv("E2E_API_URL")
        assumeNotNull(url)
        val user = System.getenv("E2E_USERNAME"); val password = System.getenv("E2E_PASSWORD")
        val install = System.currentTimeMillis() and 0x7FFFFFFF
        SimulatedEsp32(System.getenv("E2E_DEVICE_UID"), SimulatedEsp32.KEY, install).use { node ->
            node.measure(25)
            collector.collect(node.connect(), node.pairing); node.disconnect()

            // 1. No Internet: an unreachable address, everything is retained.
            val offline = SyncEngine(store, HttpBackendApi("http://127.0.0.1:9/api/v1", 500), "sim-phone")
            assertThrows(IOException::class.java) { kotlinx.coroutines.runBlocking { offline.synchronize(user, password) } }
            assertEquals(25, store.all.count { it.state == MessageState.PENDING })

            // 2. The answer is lost after the server stored the first batch.
            val real = HttpBackendApi(url)
            val lossy = object : BackendApi by real {
                override suspend fun upload(sessionId: String, payloads: List<String>): List<UploadResult> { real.upload(sessionId, payloads); throw IOException("response lost") }
            }
            assertThrows(IOException::class.java) { kotlinx.coroutines.runBlocking { SyncEngine(store, lossy, "sim-phone", 10).synchronize(user, password) } }

            // 3. The repetition is recognised by the server.
            val report = SyncEngine(store, real, "sim-phone", 10).synchronize(user, password)
            println("E2E report: $report")
            assertEquals(SyncReport(25, 10, 0), report)

            // 4. The next visit frees the ESP32 queue.
            assertEquals(25, collector.collect(node.connect(), node.pairing).confirmedToDevice)
            assertEquals(0, node.pending)
        }
    }
}
