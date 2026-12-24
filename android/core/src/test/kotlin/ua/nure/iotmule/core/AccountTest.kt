package ua.nure.iotmule.core

import com.sun.net.httpserver.HttpServer
import java.io.IOException
import java.net.ConnectException
import java.net.InetSocketAddress
import java.net.SocketTimeoutException
import java.net.UnknownHostException
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test

/** Stands for the encrypted preferences; the same object is reused to imitate an application restart. */
private class MemoryStore : CredentialStore {
    var saved = ServerSettings("", "", "")
    override var problem: String? = null
    override fun load() = saved
    override fun save(settings: ServerSettings) { saved = settings }
    override fun clearAccount() { saved = ServerSettings(saved.apiUrl, "", "") }
}

class AccountTest {
    private val url = "http://10.0.0.5:8000/api/v1"
    private val store = MemoryStore()
    private val accounts = mutableMapOf("operator" to "first", "admin" to "second")
    private var offline = false
    private val contacted = mutableListOf<String>()

    private fun start() = AccountManager(store) { address ->
        contacted += address
        object : BackendApi by FakeApi() {
            override suspend fun login(username: String, password: String) {
                if (offline) throw ConnectException("ECONNREFUSED")
                if (accounts[username] != password) throw AccountRejectedException(401, "Incorrect username or password.")
            }
        }
    }
    private inline fun <reified T : Throwable> failure(crossinline action: suspend () -> Unit): T = runBlocking {
        try { action() } catch (e: Throwable) { if (e is T) return@runBlocking e; throw e }
        throw AssertionError("expected ${T::class.simpleName}")
    }

    @Test fun `first launch asks for the account and a restart does not`() = runBlocking {
        val first = start()
        assertFalse(first.session.value.signedIn)
        first.signIn("10.0.0.5:8000", " operator ", "first")
        assertEquals(Session(url, "operator", true, null), first.session.value)
        contacted.clear()
        assertEquals(Session(url, "operator", true, null), start().session.value)
        assertTrue("restoring needs no network", contacted.isEmpty())
    }

    @Test fun `nothing is saved when a field is wrong, the password is wrong or the server is unreachable`() {
        val account = start()
        fun field(a: String, u: String, p: String) = failure<InvalidFieldException> { account.signIn(a, u, p) }.field
        assertEquals(AccountField.ADDRESS, field("", "operator", "first"))
        assertEquals(AccountField.USERNAME, field(url, "  ", "first"))
        assertEquals(AccountField.PASSWORD, field(url, "operator", ""))
        assertTrue("invalid fields are reported without contacting the server", contacted.isEmpty())
        failure<AccountRejectedException> { account.signIn(url, "operator", "wrong") }
        offline = true
        failure<ConnectException> { account.signIn(url, "operator", "first") }
        assertFalse(store.saved.complete)
        assertFalse(account.session.value.signedIn)
    }

    @Test fun `a failed change of settings keeps the working account`() = runBlocking {
        val account = start().apply { signIn(url, "operator", "first") }
        failure<AccountRejectedException> { account.signIn(url, "admin", "wrong") }
        assertEquals("operator", account.session.value.username)
        assertEquals("first", store.saved.password)
    }

    @Test fun `only the address can be changed without typing the password again`() = runBlocking {
        val account = start().apply { signIn(url, "operator", "first") }
        account.signIn("http://10.0.0.9:8000", "operator", "")
        assertEquals("http://10.0.0.9:8000/api/v1", account.session.value.apiUrl)
        assertEquals("first", store.saved.password)
        assertEquals(AccountField.PASSWORD, failure<InvalidFieldException> { account.signIn(url, "admin", "") }.field)
    }

    @Test fun `sign-out removes the account, keeps the address and allows another account`() = runBlocking {
        val account = start().apply { signIn(url, "operator", "first") }
        account.signOut()
        assertEquals(Session(url, "", false, null), account.session.value)
        assertEquals("", store.saved.password)
        assertFalse(start().session.value.signedIn)
        failure<NotSignedInException> { account.withAccount { } }
        account.signIn(url, "admin", "second")
        assertEquals("admin", start().session.value.username)
    }

    @Test fun `a password changed on the server is reported until the next sign-in`() = runBlocking {
        val account = start().apply { signIn(url, "operator", "first") }
        failure<AccountRejectedException> { account.withAccount { throw AccountRejectedException(401, "Incorrect username or password.") } }
        assertTrue("the application stays usable for reading devices", account.session.value.signedIn)
        assertEquals("Incorrect username or password.", start().session.value.problem)
        assertEquals(AccountField.PASSWORD, failure<InvalidFieldException> { account.signIn(url, "operator", "") }.field)
        accounts["operator"] = "changed"
        account.signIn(url, "operator", "changed")
        assertNull(account.session.value.problem)
    }

    @Test fun `other failures and an outdated refusal do not mark the account`() = runBlocking {
        val account = start().apply { signIn(url, "operator", "first") }
        failure<ApiException> { account.withAccount { throw ApiException(403, "role") } }
        assertNull(account.session.value.problem)
        failure<AccountRejectedException> {
            account.withAccount { account.signIn(url, "admin", "second"); throw AccountRejectedException(401, "old") }
        }
        assertNull(account.session.value.problem)
    }

    @Test fun `server address`() {
        assertEquals(url, normalizeApiUrl(" http://10.0.0.5:8000/api/v1/ "))
        assertEquals(url, normalizeApiUrl("10.0.0.5:8000"))
        assertEquals("https://iot.example.test/api/v1", normalizeApiUrl("HTTPS://iot.example.test"))
        assertEquals("https://example.test/iot/api/v1", normalizeApiUrl("https://example.test/iot/api/v1"))
        for (bad in listOf("", "  ", "ftp://10.0.0.5", "http://", "http://10.0.0.5:8000/docs", "10.0.0.5 :8000", "http://10.0.0.5:99999",
            "http://user:secret@10.0.0.5", "http://10.0.0.5/api/v1?x=1")) assertNull(bad, normalizeApiUrl(bad))
    }

    @Test fun `messages are readable and settings never print the password`() {
        for (raw in listOf(UnknownHostException("10.x"), ConnectException("ECONNREFUSED"), SocketTimeoutException("timeout"), IllegalStateException("x[0]"))) {
            assertFalse(userMessage(raw).contains(raw.message!!))
        }
        assertEquals("Own text", userMessage(IOException("Own text")))
        assertTrue(userMessage(ApiException(503, "HTTP 503")).contains("temporarily"))
        assertFalse(ServerSettings(url, "operator", "top-secret").toString().contains("top-secret"))
    }

    /** Real HTTP client against a local server that answers like the backend, a proxy or a foreign device. */
    @Test fun `login answers of the server`() {
        fun login(code: Int, body: String): Throwable? {
            val server = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
            server.createContext("/") { it.requestBody.readBytes(); it.sendResponseHeaders(code, body.length.toLong()); it.responseBody.use { out -> out.write(body.toByteArray()) } }
            server.start()
            return try {
                runBlocking { runCatching { HttpBackendApi("http://127.0.0.1:${server.address.port}/api/v1").login("u", "p") }.exceptionOrNull() }
            } finally { server.stop(0) }
        }
        fun error(text: String) = """{"error":{"code":"x","message":"$text"}}"""
        assertNull(login(200, """{"access_token":"t"}"""))
        assertTrue(login(401, error("Invalid username or password.")) is AccountRejectedException)
        assertEquals("User account is deactivated.", (login(403, error("User account is deactivated.")) as AccountRejectedException).message)
        for ((code, body) in listOf(200 to "<html></html>", 200 to "{}", 404 to "", 503 to "")) {
            val failure = login(code, body)
            assertNotNull(failure); assertFalse(failure is AccountRejectedException); assertTrue(failure is IOException)
        }
    }

    /** Runs only when the variables of the isolated test server are set, see SimulatedDeviceTest. */
    @Test fun `real backend accepts the account and refuses a wrong password`() = runBlocking {
        val address = System.getenv("E2E_API_URL"); val name = System.getenv("E2E_USERNAME"); val password = System.getenv("E2E_PASSWORD")
        assumeTrue("E2E_API_URL is not set", address != null && name != null && password != null)
        val account = AccountManager(store)
        failure<AccountRejectedException> { account.signIn(address, name, "definitely-wrong") }
        account.signIn(address, name, password)
        assertTrue(AccountManager(store).session.value.signedIn)
    }
}
