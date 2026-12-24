package ua.nure.iotmule.core

import java.io.IOException
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test

class SyncEngineTest {
    private val store = InMemoryMessageStore()
    private val api = FakeApi()
    private val engine = SyncEngine(store, api, "test-phone", batchSize = 2)

    private suspend fun fill(count: Int, device: String = "NODE") = repeat(count) {
        store.insertIfAbsent(StoredMessage("$device-$it", device, it + 1L, """{"message_uid":"$device-$it"}"""))
    }
    private suspend fun sync() = engine.synchronize("user", "password")
    private suspend fun expectFailure() = try { sync(); fail("expected a failure") } catch (_: IOException) { }
    private fun count(state: MessageState) = store.all.count { it.state == state }

    @Test fun `all batches of all devices are stored, acknowledged and completed`() = runTest {
        fill(5); fill(3, "OTHER")
        assertEquals(SyncReport(8, 0, 0), sync())
        assertEquals(8, api.acknowledged.size)
        assertEquals(listOf("completed", "completed"), api.sessions)
        assertEquals(8, count(MessageState.SYNCED))
    }

    @Test fun `without internet everything is retained and nothing is marked`() = runTest {
        fill(3)
        api.fault = { throw IOException("no route to host") }
        expectFailure()
        assertEquals(3, count(MessageState.PENDING))
        api.fault = {}
        assertEquals(3, sync().synced)
    }

    @Test fun `lost response is repaired by the duplicate answer`() = runTest {
        fill(2)
        api.loseResponse = { throw IOException("timeout") }
        expectFailure()
        assertEquals(2, api.stored.size) // the server has them, the phone does not know it
        assertEquals(2, count(MessageState.PENDING))
        api.loseResponse = {}
        assertEquals(SyncReport(2, 2, 0), sync())
        assertEquals(2, api.stored.size)
    }

    @Test fun `failed acknowledgement keeps the message pending`() = runTest {
        fill(2)
        api.fault = { if (it == "ack") throw ApiException(503, "unavailable") }
        expectFailure()
        assertEquals(2, count(MessageState.PENDING))
        assertEquals(listOf("failed"), api.sessions)
    }

    @Test fun `interrupted session is closed as partial and only the rest is repeated`() = runTest {
        fill(4)
        var uploads = 0
        api.fault = { if (it == "upload" && ++uploads == 2) throw IOException("connection reset") }
        expectFailure()
        assertEquals(listOf("partial"), api.sessions)
        assertEquals(2, count(MessageState.SYNCED))
        api.fault = {}
        assertEquals(SyncReport(2, 0, 0), sync())
    }

    @Test fun `rejected message is kept with its reason and does not block others`() = runTest {
        fill(3)
        api.rejectUids += "NODE-1"
        assertEquals(SyncReport(2, 0, 1), sync())
        assertEquals("invalid", store.all.single { it.state == MessageState.REJECTED }.error)
        assertEquals(listOf("partial"), api.sessions)
    }

    @Test fun `parallel synchronizations do not send twice`() = runTest {
        fill(6)
        val reports = List(3) { async { sync() } }.awaitAll()
        assertEquals(6, reports.sumOf { it.synced })
        assertEquals(0, reports.sumOf { it.duplicates })
    }

    @Test fun `nothing to send needs no login`() = runTest {
        assertEquals(SyncReport(0, 0, 0), sync())
        assertTrue(api.logins == 0 && api.sessions.isEmpty())
    }
}
