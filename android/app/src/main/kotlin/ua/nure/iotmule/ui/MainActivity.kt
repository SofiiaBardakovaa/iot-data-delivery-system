package ua.nure.iotmule.ui

import android.graphics.Color
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // The palette is light, so the bar icons must stay dark in the dark mode of the phone too.
        val bars = SystemBarStyle.light(Color.TRANSPARENT, Color.TRANSPARENT)
        enableEdgeToEdge(statusBarStyle = bars, navigationBarStyle = bars)
        setContent {
            MaterialTheme(MuleColors) { Surface(Modifier.fillMaxSize()) { Root(viewModel()) } }
        }
    }
}

/** The saved account decides whether the sign-in form or the application is shown. */
@Composable
private fun Root(model: MainViewModel) {
    val session by model.session.collectAsStateWithLifecycle()
    val screen by model.screen.collectAsStateWithLifecycle()
    val form by model.form.collectAsStateWithLifecycle()
    var manual by rememberSaveable { mutableStateOf(false) }

    if (!session.signedIn) {
        AccountScreen(form, session, { model.form.value = it }, model::signIn, onBack = null)
        return
    }
    BackHandler(enabled = screen != Screen.MAIN, onBack = model::back)
    when (screen) {
        Screen.MAIN -> MainScreen(model, session, onManual = { manual = true })
        Screen.SETTINGS -> AccountScreen(form, session, { model.form.value = it }, model::signIn, onBack = model::back)
        Screen.SCANNER -> {
            val scan by model.scan.collectAsStateWithLifecycle()
            ScannerScreen(scan, model::onQrCode, onBack = model::back, onManual = { model.back(); manual = true })
        }
    }
    if (manual) ManualEntryDialog(onDismiss = { manual = false }) { manual = false; model.addDevice(it) }
}
