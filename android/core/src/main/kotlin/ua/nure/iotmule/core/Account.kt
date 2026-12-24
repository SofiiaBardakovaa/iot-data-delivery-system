package ua.nure.iotmule.core

import java.io.IOException
import java.net.URI
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext

class ServerSettings(val apiUrl: String, val username: String, val password: String) {
    val complete get() = apiUrl.isNotBlank() && username.isNotBlank() && password.isNotEmpty()
    override fun toString() = "ServerSettings($apiUrl, $username)" // the password must never reach a log
}

/** Persistent storage of one account. The implementation encrypts the password. */
interface CredentialStore {
    fun load(): ServerSettings
    fun save(settings: ServerSettings)
    /** Removes the username and the password; the server address stays for the next sign-in. */
    fun clearAccount()
    /** Why the server refused the saved account, or null. It survives a restart of the application. */
    var problem: String?
}

/** What the user interface may know about the account: everything except the password. */
data class Session(val apiUrl: String, val username: String, val signedIn: Boolean, val problem: String?)

enum class AccountField { ADDRESS, USERNAME, PASSWORD }

/** A field was filled in incorrectly; the server was not contacted. */
class InvalidFieldException(val field: AccountField, message: String) : IOException(message)

class NotSignedInException : IOException("Sign in to the server first.")

/**
 * Sign-in, restoring and sign-out. The backend issues short-lived tokens, so the account itself is
 * kept and every synchronization logs in again, as before.
 */
class AccountManager(
    private val store: CredentialStore,
    private val connect: (apiUrl: String) -> BackendApi = { HttpBackendApi(it) },
) {
    private val mutex = Mutex()
    private val current = MutableStateFlow(read())
    val session: StateFlow<Session> = current.asStateFlow()

    /** Nothing is saved until the server has accepted the account. */
    suspend fun signIn(address: String, username: String, password: String) = mutex.withLock {
        val url = normalizeApiUrl(address)
            ?: throw InvalidFieldException(AccountField.ADDRESS, "Enter an address like http://192.168.0.10:8000/api/v1")
        val name = username.trim()
        if (name.isEmpty()) throw InvalidFieldException(AccountField.USERNAME, "Enter the username.")
        withContext(Dispatchers.IO) {
            val saved = store.load()
            // Correcting only the address must not require the password again, unless the server refused it.
            val secret = password.ifEmpty { if (name == saved.username && store.problem == null) saved.password else "" }
            if (secret.isEmpty()) throw InvalidFieldException(AccountField.PASSWORD, "Enter the password.")
            connect(url).login(name, secret)
            store.save(ServerSettings(url, name, secret))
            store.problem = null
            current.value = read()
        }
    }

    suspend fun signOut() = mutex.withLock {
        withContext(Dispatchers.IO) {
            store.clearAccount()
            store.problem = null
            current.value = read()
        }
    }

    /** Runs [action] with the saved account and remembers when the server no longer accepts it. */
    suspend fun <T> withAccount(action: suspend (ServerSettings) -> T): T {
        val used = withContext(Dispatchers.IO) { store.load() }
        if (!used.complete) throw NotSignedInException()
        return try {
            action(used)
        } catch (failure: AccountRejectedException) {
            mutex.withLock {
                withContext(Dispatchers.IO) {
                    // The user may have signed in differently while the request was running.
                    val now = store.load()
                    if (now.apiUrl == used.apiUrl && now.username == used.username && now.password == used.password) {
                        store.problem = failure.message
                        current.value = read()
                    }
                }
            }
            throw failure
        }
    }

    private fun read() = store.load().let { Session(it.apiUrl, it.username, it.complete, store.problem) }
}

/** Accepts the full API address or only `host:port`; returns null when it cannot be a server address. */
fun normalizeApiUrl(input: String): String? {
    val text = input.trim().trimEnd('/')
    if (text.isEmpty() || text.endsWith(":") || text.any(Char::isWhitespace)) return null // ":" is left of a bare "http://"
    val uri = runCatching { URI(if ("://" in text) text else "http://$text") }.getOrNull() ?: return null
    val scheme = uri.scheme?.lowercase()
    if (scheme != "http" && scheme != "https") return null
    if (uri.host.isNullOrEmpty() || uri.port == 0 || uri.port > 65535) return null
    if (uri.rawUserInfo != null || uri.rawQuery != null || uri.rawFragment != null) return null
    val path = uri.rawPath.orEmpty().ifEmpty { "/api/v1" }
    if (!path.endsWith("/api/v1")) return null
    return "$scheme://${uri.rawAuthority}$path"
}
