package ua.nure.iotmule.ui

import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import ua.nure.iotmule.R
import ua.nure.iotmule.core.AccountField
import ua.nure.iotmule.core.Session

/** First sign-in, and the same form later as "Server settings" ([onBack] is then not null). */
@Composable
fun AccountScreen(form: AccountForm, session: Session, onEdit: (AccountForm) -> Unit, onSubmit: () -> Unit, onBack: (() -> Unit)?) {
    Scaffold(
        contentWindowInsets = SafeArea,
        topBar = { if (onBack != null) AppBar("Server settings", onBack) },
    ) { padding ->
        Box(Modifier.fillMaxSize().padding(padding).verticalScroll(rememberScrollState()), contentAlignment = Alignment.TopCenter) {
            Column(Modifier.widthIn(max = 480.dp).fillMaxWidth().padding(24.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
                if (onBack == null) {
                    Image(painterResource(R.drawable.ic_launcher), contentDescription = null, Modifier.size(64.dp))
                    Text("IoT Data Mule", style = MaterialTheme.typography.headlineMedium)
                    Text(
                        "Sign in to your IoT server. You need to do this only once on this phone.",
                        style = MaterialTheme.typography.bodyLarge, color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
                val problem = form.error ?: session.problem?.let { "$it Sign in again." }
                if (problem != null && form.errorField == null) {
                    Notice(problem, isError = true, Modifier.semantics { liveRegion = LiveRegionMode.Polite })
                }
                AccountFields(form, onEdit, onSubmit, passwordOptional = session.signedIn && session.problem == null)
                Button(onClick = onSubmit, enabled = !form.busy, modifier = Modifier.fillMaxWidth().heightIn(min = 52.dp)) {
                    if (form.busy) {
                        CircularProgressIndicator(Modifier.size(20.dp), color = MaterialTheme.colorScheme.primary, strokeWidth = 2.dp)
                        Text("Checking…", Modifier.padding(start = 12.dp))
                    } else {
                        Text(if (onBack == null) "Sign in" else "Check and save")
                    }
                }
            }
        }
    }
}

@Composable
private fun AccountFields(form: AccountForm, onEdit: (AccountForm) -> Unit, onSubmit: () -> Unit, passwordOptional: Boolean) {
    var visible by remember { mutableStateOf(false) }
    fun hint(field: AccountField, usual: String?): (@Composable () -> Unit)? =
        (if (form.errorField == field) form.error else usual)?.let { { Text(it) } }

    OutlinedTextField(
        form.address, { onEdit(form.edit(address = it)) }, Modifier.fillMaxWidth(), enabled = !form.busy, singleLine = true,
        label = { Text("Server API address") }, placeholder = { Text("http://192.168.0.10:8000/api/v1") },
        isError = form.errorField == AccountField.ADDRESS,
        supportingText = hint(AccountField.ADDRESS, "The computer with the server, for example 192.168.0.10:8000"),
        keyboardOptions = KeyboardOptions(KeyboardCapitalization.None, autoCorrectEnabled = false, KeyboardType.Uri, ImeAction.Next),
    )
    OutlinedTextField(
        form.username, { onEdit(form.edit(username = it)) }, Modifier.fillMaxWidth(), enabled = !form.busy, singleLine = true,
        label = { Text("Username") },
        isError = form.errorField == AccountField.USERNAME, supportingText = hint(AccountField.USERNAME, null),
        keyboardOptions = KeyboardOptions(KeyboardCapitalization.None, autoCorrectEnabled = false, KeyboardType.Text, ImeAction.Next),
    )
    OutlinedTextField(
        form.password, { onEdit(form.edit(password = it)) }, Modifier.fillMaxWidth(), enabled = !form.busy, singleLine = true,
        label = { Text("Password") },
        isError = form.errorField == AccountField.PASSWORD,
        supportingText = hint(AccountField.PASSWORD, if (passwordOptional) "Leave empty to keep the saved password" else null),
        visualTransformation = if (visible) VisualTransformation.None else PasswordVisualTransformation(),
        trailingIcon = { TextButton(onClick = { visible = !visible }) { Text(if (visible) "Hide" else "Show") } },
        keyboardOptions = KeyboardOptions(KeyboardCapitalization.None, autoCorrectEnabled = false, KeyboardType.Password, ImeAction.Done),
        keyboardActions = KeyboardActions(onDone = { onSubmit() }),
    )
}
