package ua.nure.iotmule.ui

import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import ua.nure.iotmule.R
import ua.nure.iotmule.core.Session
import ua.nure.iotmule.data.DeviceCounters

private val BLE_PERMISSIONS =
    if (Build.VERSION.SDK_INT >= 31) arrayOf(Manifest.permission.BLUETOOTH_SCAN, Manifest.permission.BLUETOOTH_CONNECT)
    else arrayOf(Manifest.permission.ACCESS_FINE_LOCATION)

@Composable
fun MainScreen(model: MainViewModel, session: Session, onManual: () -> Unit) {
    val state by model.state.collectAsStateWithLifecycle()
    val devices by model.devices.collectAsStateWithLifecycle()
    var requested by rememberSaveable { mutableStateOf<String?>(null) }
    val context = LocalContext.current
    val idle = state.busy == null

    val permissions = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { granted ->
        val uid = requested
        if (granted.isNotEmpty() && granted.values.all { it } && uid != null) model.collect(uid)
        else model.report("The device cannot be read without the Bluetooth permission. Allow it in the phone settings.")
    }
    fun collect(uid: String) {
        if (BLE_PERMISSIONS.all { ContextCompat.checkSelfPermission(context, it) == PackageManager.PERMISSION_GRANTED }) model.collect(uid)
        else { requested = uid; permissions.launch(BLE_PERMISSIONS) }
    }

    Scaffold(
        contentWindowInsets = SafeArea,
        topBar = { AppBar("IoT Data Mule") { AccountMenu(session, idle, model::openSettings, model::signOut) } },
    ) { padding ->
        Column(Modifier.fillMaxSize().padding(padding), horizontalAlignment = Alignment.CenterHorizontally) {
            // Outside the scrolling part: progress and errors are always visible.
            Column(Modifier.widthIn(max = 640.dp).padding(horizontal = 16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                state.busy?.let {
                    Text(it, Modifier.semantics { liveRegion = LiveRegionMode.Polite })
                    LinearProgressIndicator(Modifier.fillMaxWidth())
                }
                state.message?.let {
                    Notice(it, state.isError, Modifier.semantics { liveRegion = LiveRegionMode.Polite }) {
                        TextButton(onClick = model::dismissMessage) { Text("Close") }
                    }
                }
                session.problem?.let {
                    Notice("$it Messages stay on the phone until you sign in again.", isError = true) {
                        TextButton(onClick = model::openSettings, enabled = idle) { Text("Sign in") }
                    }
                }
            }
            Column(
                Modifier.verticalScroll(rememberScrollState()).widthIn(max = 640.dp).padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(16.dp),
            ) {
                SynchronizationCard(devices.orEmpty().sumOf { it.pending }, idle, model::synchronize)
                Text("Devices", style = MaterialTheme.typography.titleLarge)
                if (devices?.isEmpty() == true) {
                    Text("No devices yet. Scan the QR code of your ESP32 to add it.", color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                devices.orEmpty().forEach { DeviceCard(it, idle) { collect(it.uid) } }
                Button(model::openScanner, Modifier.fillMaxWidth().heightIn(min = 52.dp), enabled = idle) { Text("Scan QR code") }
                TextButton(onManual, Modifier.fillMaxWidth().heightIn(min = 48.dp), enabled = idle) { Text("Enter code manually") }
            }
        }
    }
}

@Composable
private fun AccountMenu(session: Session, enabled: Boolean, onSettings: () -> Unit, onSignOut: () -> Unit) {
    var open by remember { mutableStateOf(false) }
    var confirm by rememberSaveable { mutableStateOf(false) }
    Box {
        IconButton(onClick = { open = true }) {
            Icon(painterResource(R.drawable.ic_account), contentDescription = "Account and server settings", tint = MaterialTheme.colorScheme.primary)
        }
        DropdownMenu(open, onDismissRequest = { open = false }) {
            Column(Modifier.widthIn(max = 280.dp).padding(horizontal = 12.dp, vertical = 8.dp)) {
                Text(session.username, style = MaterialTheme.typography.titleMedium)
                Text(session.apiUrl, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            HorizontalDivider()
            DropdownMenuItem({ Text("Server settings") }, enabled = enabled, onClick = { open = false; onSettings() })
            DropdownMenuItem({ Text("Sign out / change account") }, enabled = enabled, onClick = { open = false; confirm = true })
        }
    }
    if (confirm) AlertDialog(
        onDismissRequest = { confirm = false },
        title = { Text("Sign out?") },
        text = { Text("Your devices and collected messages stay on this phone. They will be sent after the next sign-in.") },
        confirmButton = { TextButton(onClick = { confirm = false; onSignOut() }) { Text("Sign out") } },
        dismissButton = { TextButton(onClick = { confirm = false }) { Text("Cancel") } },
    )
}

@Composable
private fun SynchronizationCard(pending: Int, enabled: Boolean, onSend: () -> Unit) = Section {
    Text("Synchronization", style = MaterialTheme.typography.titleMedium)
    Text(
        if (pending == 0) "No messages are waiting to be sent." else "Messages waiting to be sent: $pending",
        color = MaterialTheme.colorScheme.onSurfaceVariant,
    )
    Button(onSend, Modifier.fillMaxWidth().heightIn(min = 52.dp), enabled = enabled) { Text("Send to server") }
}

@Composable
private fun DeviceCard(device: DeviceCounters, enabled: Boolean, onCollect: () -> Unit) = Section {
    Text(device.uid, style = MaterialTheme.typography.titleMedium)
    Counter("Waiting to be sent to the server", device.pending)
    Counter("On the server, device not yet informed", device.awaitingDevice)
    Counter("Completed", device.done)
    if (device.rejected > 0) Counter("Rejected by the server", device.rejected, MaterialTheme.colorScheme.error)
    OutlinedButton(onCollect, Modifier.fillMaxWidth().heightIn(min = 52.dp), enabled = enabled) { Text("Read over BLE") }
}

@Composable
private fun Counter(label: String, value: Int, color: Color = Color.Unspecified) = Row(Modifier.fillMaxWidth()) {
    Text(label, Modifier.weight(1f).padding(end = 12.dp), color = color)
    Text("$value", color = color, style = MaterialTheme.typography.titleMedium)
}

@Composable
private fun Section(content: @Composable ColumnScope.() -> Unit) = Card(Modifier.fillMaxWidth()) {
    Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp), content = content)
}

/** For a phone without a camera or a damaged label. The text contains the key, so it is masked and never saved. */
@Composable
fun ManualEntryDialog(onDismiss: () -> Unit, onAdd: (String) -> Unit) {
    var text by remember { mutableStateOf("") }
    var visible by remember { mutableStateOf(false) }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Enter code manually") },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text("Type “ble pairing” in the ESP32 serial console and enter the line that starts with “iotmule:1:”.")
                OutlinedTextField(
                    text, { text = it }, Modifier.fillMaxWidth(), label = { Text("Pairing code") }, singleLine = true,
                    visualTransformation = if (visible) VisualTransformation.None else PasswordVisualTransformation(),
                    trailingIcon = { TextButton(onClick = { visible = !visible }) { Text(if (visible) "Hide" else "Show") } },
                    keyboardOptions = KeyboardOptions(autoCorrectEnabled = false, keyboardType = KeyboardType.Password),
                )
            }
        },
        confirmButton = { TextButton(onClick = { onAdd(text) }, enabled = text.isNotBlank()) { Text("Add") } },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } },
    )
}
