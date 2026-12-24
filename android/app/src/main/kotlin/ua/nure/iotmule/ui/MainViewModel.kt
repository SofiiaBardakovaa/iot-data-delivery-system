package ua.nure.iotmule.ui

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import java.io.IOException
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import ua.nure.iotmule.App
import ua.nure.iotmule.core.AccountField
import ua.nure.iotmule.core.InvalidFieldException
import ua.nure.iotmule.core.Pairing
import ua.nure.iotmule.core.userMessage

enum class Screen { MAIN, SCANNER, SETTINGS }

/** Progress and result shown on the main screen. */
data class UiState(val busy: String? = null, val message: String? = null, val isError: Boolean = false)

/**
 * Sign-in form. It lives in the ViewModel and not in saved instance state: it survives rotation,
 * but Android never writes the typed password to the disk.
 */
class AccountForm(
    val address: String = "",
    val username: String = "",
    val password: String = "",
    val busy: Boolean = false,
    val error: String? = null,
    val errorField: AccountField? = null,
) {
    fun edit(address: String = this.address, username: String = this.username, password: String = this.password) =
        AccountForm(address, username, password)
    fun with(busy: Boolean = false, error: String? = null, errorField: AccountField? = null) =
        AccountForm(address, username, password, busy, error, errorField)
}

sealed interface ScanState {
    data object Scanning : ScanState
    data object Detected : ScanState
    data class Failed(val message: String) : ScanState
}

private const val NOT_A_DEVICE_CODE = "This is not a Data Mule device code. Use the code printed for your ESP32."

class MainViewModel(application: Application) : AndroidViewModel(application) {
    private val app = application as App
    val session = app.account.session
    val devices = app.dao.counters().stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), null)
    val state = MutableStateFlow(UiState())
    val screen = MutableStateFlow(Screen.MAIN)
    val form = MutableStateFlow(savedForm())
    val scan = MutableStateFlow<ScanState>(ScanState.Scanning)
    private var scanJob: Job? = null

    // ---- Account

    private fun savedForm() = session.value.let { AccountForm(it.apiUrl, it.username) }

    fun openSettings() { form.value = savedForm(); screen.value = Screen.SETTINGS }

    fun signIn() {
        val entered = form.value
        if (entered.busy) return
        form.value = entered.with(busy = true)
        viewModelScope.launch {
            try {
                app.signIn(entered.address, entered.username, entered.password)
                form.value = savedForm() // drops the typed password
                state.value = UiState(message = "Signed in as ${session.value.username}.")
                screen.value = Screen.MAIN
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (failure: InvalidFieldException) {
                form.value = entered.with(error = failure.message, errorField = failure.field)
            } catch (failure: Exception) {
                form.value = entered.with(error = userMessage(failure))
            }
        }
    }

    fun signOut() {
        viewModelScope.launch {
            val failure = runCatching { app.signOut() }.exceptionOrNull()
            state.value = if (failure == null) UiState() else UiState(message = userMessage(failure), isError = true)
            form.value = savedForm()
            screen.value = Screen.MAIN
        }
    }

    // ---- Operations of the main screen

    private fun run(title: String, action: suspend () -> String) {
        if (state.value.busy != null) return
        state.value = UiState(busy = title)
        viewModelScope.launch {
            state.value = try {
                UiState(message = action())
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (failure: SecurityException) {
                UiState(message = "Bluetooth permission has not been granted.", isError = true)
            } catch (failure: Exception) {
                UiState(message = userMessage(failure), isError = true)
            }
        }
    }

    fun report(text: String) { state.value = UiState(message = text, isError = true) }
    fun dismissMessage() = state.update { if (it.busy == null) UiState() else it }
    fun back() { screen.value = Screen.MAIN }

    fun addDevice(text: String) = run("Adding the device…") {
        val pairing = Pairing.parse(text) ?: throw IOException(NOT_A_DEVICE_CODE)
        app.addDevice(pairing)
        "Device “${pairing.deviceUid}” added."
    }

    fun collect(uid: String) = run("Searching for “$uid” and reading…") {
        val r = app.collect(uid) { count -> state.value = UiState(busy = "Messages received: $count") }
        buildString {
            append("New: ${r.newMessages}, already stored: ${r.alreadyStored}, confirmed to the device: ${r.confirmedToDevice}.")
            if (r.damaged > 0) append(" Damaged: ${r.damaged}, they remain on the device.")
            if (r.untimed > 0) append(" Without a measurement time: ${r.untimed}, the ESP32 will send them itself.")
        }
    }

    fun synchronize() = run("Synchronizing with the server…") {
        val r = app.synchronize()
        if (r.synced + r.rejected == 0) "There are no messages to send."
        else "Confirmed by the server: ${r.synced} (already there: ${r.duplicates}), rejected: ${r.rejected}."
    }

    // ---- QR scanner

    fun openScanner() {
        scanJob?.cancel()
        scan.value = ScanState.Scanning
        state.value = UiState()
        screen.value = Screen.SCANNER
    }

    /** The contents hold the pairing key, so they never appear in a message or a log. */
    fun onQrCode(contents: String) {
        if (scan.value != ScanState.Scanning) return
        scan.value = ScanState.Detected
        scanJob = viewModelScope.launch {
            val problem = try {
                val pairing = Pairing.parse(contents)
                if (pairing == null) NOT_A_DEVICE_CODE
                else {
                    app.addDevice(pairing)
                    state.value = UiState(message = "Device “${pairing.deviceUid}” added.")
                    null
                }
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (failure: Exception) {
                "The device could not be saved. Try again."
            }
            if (problem == null) {
                delay(700) // long enough to notice the green frame
                if (screen.value == Screen.SCANNER) screen.value = Screen.MAIN
            } else {
                scan.value = ScanState.Failed(problem)
                delay(3_000)
                scan.value = ScanState.Scanning
            }
        }
    }
}
