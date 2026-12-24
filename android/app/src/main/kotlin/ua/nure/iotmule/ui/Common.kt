package ua.nure.iotmule.ui

import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.WindowInsetsSides
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.only
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.dp
import ua.nure.iotmule.R

/** The palette of the web client (web/src/styles.css), so both clients look like one product. */
val MuleColors = lightColorScheme(
    primary = Color(0xFF1D5C63), onPrimary = Color.White,
    primaryContainer = Color(0xFFDCEBEC), onPrimaryContainer = Color(0xFF10363B),
    secondaryContainer = Color(0xFFDCEBEC), onSecondaryContainer = Color(0xFF10363B),
    background = Color(0xFFF3F6F6), onBackground = Color(0xFF14282B),
    surface = Color(0xFFF3F6F6), onSurface = Color(0xFF14282B), onSurfaceVariant = Color(0xFF566A6D),
    surfaceContainerLow = Color.White, surfaceContainer = Color.White, surfaceContainerHigh = Color.White,
    surfaceContainerHighest = Color.White,
    outline = Color(0xFF72868A), outlineVariant = Color(0xFFD7E0E0),
    error = Color(0xFFC92F30), errorContainer = Color(0xFFFBE4E4), onErrorContainer = Color(0xFF7A1718),
)

/** Status bar, navigation bar, camera cutout and keyboard. */
val SafeArea: WindowInsets @Composable get() = WindowInsets.safeDrawing

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun AppBar(title: String, onBack: (() -> Unit)? = null, actions: @Composable RowScope.() -> Unit = {}) = TopAppBar(
    title = { Text(title) },
    navigationIcon = {
        if (onBack != null) IconButton(onClick = onBack) { Icon(painterResource(R.drawable.ic_back), contentDescription = "Back") }
    },
    actions = actions,
    windowInsets = SafeArea.only(WindowInsetsSides.Horizontal + WindowInsetsSides.Top),
)

/** Result or problem in words; [action] is an optional button on the right. */
@Composable
fun Notice(text: String, isError: Boolean, modifier: Modifier = Modifier, action: @Composable () -> Unit = {}) = Surface(
    modifier.fillMaxWidth(),
    shape = MaterialTheme.shapes.medium,
    color = if (isError) MaterialTheme.colorScheme.errorContainer else MaterialTheme.colorScheme.primaryContainer,
) {
    Row(Modifier.padding(start = 16.dp, end = 8.dp, top = 4.dp, bottom = 4.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(text, Modifier.weight(1f).padding(vertical = 10.dp), style = MaterialTheme.typography.bodyMedium)
        action()
    }
}
