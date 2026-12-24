package ua.nure.iotmule.ui

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Rect
import android.net.Uri
import android.provider.Settings
import androidx.activity.compose.LocalActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.displayCutout
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.systemBars
import androidx.compose.foundation.layout.union
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.RoundRect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathFillType
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import androidx.core.view.WindowCompat
import androidx.lifecycle.compose.LifecycleResumeEffect
import com.google.zxing.BarcodeFormat
import com.journeyapps.barcodescanner.BarcodeView
import com.journeyapps.barcodescanner.CameraPreview
import com.journeyapps.barcodescanner.DefaultDecoderFactory
import com.journeyapps.barcodescanner.camera.CenterCropStrategy
import ua.nure.iotmule.R

private val Success = Color(0xFF3DDC84)
private val Failure = Color(0xFFFF8A80)

/**
 * Full-screen scanner inside the application. The activity bundled with the ZXing library is not
 * used: it forces landscape and centres its frame in the whole window, under the system bars.
 */
@Composable
fun ScannerScreen(scan: ScanState, onCode: (String) -> Unit, onBack: () -> Unit, onManual: () -> Unit) {
    val context = LocalContext.current
    fun cameraAllowed() = ContextCompat.checkSelfPermission(context, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED
    var allowed by remember { mutableStateOf(cameraAllowed()) }
    // The user can also grant the permission in the system settings and come back.
    LifecycleResumeEffect(Unit) { allowed = cameraAllowed(); onPauseOrDispose { } }
    LightSystemBarIcons()

    Box(Modifier.fillMaxSize().background(Color.Black)) {
        if (allowed) CameraArea(scan, onCode) else PermissionRequest({ allowed = it }, onManual)
        Row(
            Modifier.windowInsetsPadding(BarsAndCutout).padding(4.dp).heightIn(min = 56.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically,
        ) {
            IconButton(onClick = onBack, Modifier.size(48.dp).background(Color.Black.copy(alpha = 0.55f), CircleShape)) {
                Icon(painterResource(R.drawable.ic_back), contentDescription = "Back", tint = Color.White)
            }
            Text("Scan device code", color = Color.White, style = MaterialTheme.typography.titleLarge, maxLines = 1)
        }
    }
}

// Without the keyboard inset: its closing animation must not move the frame.
private val BarsAndCutout: WindowInsets
    @Composable get() = WindowInsets.systemBars.union(WindowInsets.displayCutout)

@Composable
private fun CameraArea(scan: ScanState, onCode: (String) -> Unit) = BoxWithConstraints(Modifier.fillMaxSize()) {
    val density = LocalDensity.current
    val direction = LocalLayoutDirection.current
    val insets = BarsAndCutout
    val frame = with(density) {
        scanFrame(
            constraints.maxWidth, constraints.maxHeight,
            insets.getLeft(this, direction), insets.getTop(this), insets.getRight(this, direction), insets.getBottom(this),
            reserve = (72.dp * fontScale.coerceIn(1f, 1.6f)).roundToPx(), maxSize = 320.dp.roundToPx(),
        )
    }
    var cameraFailed by remember { mutableStateOf(false) }
    var attempt by remember { mutableIntStateOf(0) }
    if (!cameraFailed) {
        // A new size (rotation, split screen) gets a new preview, so the decoder never uses an old frame.
        key(frame, constraints, attempt) { CameraPreviewView(frame, scan == ScanState.Scanning, onCode) { cameraFailed = true } }
    }

    val color = when (scan) {
        ScanState.Scanning -> Color.White
        ScanState.Detected -> Success
        is ScanState.Failed -> Failure
    }
    Canvas(Modifier.fillMaxSize()) {
        val position = Offset(frame.left.toFloat(), frame.top.toFloat())
        val square = Size(frame.size.toFloat(), frame.size.toFloat())
        val corner = CornerRadius(20.dp.toPx())
        val shade = Path().apply {
            fillType = PathFillType.EvenOdd
            addRect(androidx.compose.ui.geometry.Rect(Offset.Zero, size))
            addRoundRect(RoundRect(androidx.compose.ui.geometry.Rect(position, square), corner))
        }
        drawPath(shade, Color.Black.copy(alpha = 0.6f))
        drawRoundRect(color, position, square, corner, style = Stroke(if (scan == ScanState.Scanning) 3.dp.toPx() else 6.dp.toPx()))
    }

    val haptic = LocalHapticFeedback.current
    LaunchedEffect(scan) { if (scan != ScanState.Scanning) haptic.performHapticFeedback(HapticFeedbackType.LongPress) }

    Column(
        Modifier.windowInsetsPadding(insets).fillMaxWidth()
            .padding(top = with(density) { (frame.bottom - insets.getTop(this)).coerceAtLeast(0).toDp() })
            .padding(horizontal = 24.dp, vertical = 12.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Text(
            when {
                cameraFailed -> "The camera could not be started. Close other applications that use it."
                scan == ScanState.Detected -> "✓ QR code detected"
                scan is ScanState.Failed -> scan.message
                else -> "Place the ESP32 QR code inside the frame"
            },
            Modifier.widthIn(max = 480.dp).semantics { liveRegion = LiveRegionMode.Polite },
            color = if (cameraFailed) Failure else color, textAlign = TextAlign.Center, style = MaterialTheme.typography.bodyLarge,
        )
        if (cameraFailed) TextButton(onClick = { cameraFailed = false; attempt++ }) { Text("Try again", color = Color.White) }
    }
}

/** ZXing camera preview that decodes exactly the frame drawn on the screen. */
private class FramedBarcodeView(context: Context, private val frame: ScanFrame) : BarcodeView(context) {
    override fun calculateFramingRect(container: Rect, surface: Rect): Rect {
        val area = Rect(frame.left, frame.top, frame.right, frame.bottom)
        return if (area.intersect(surface)) area else super.calculateFramingRect(container, surface)
    }
}

@Composable
private fun CameraPreviewView(frame: ScanFrame, decoding: Boolean, onCode: (String) -> Unit, onError: () -> Unit) {
    val context = LocalContext.current
    val currentOnCode by rememberUpdatedState(onCode)
    val currentOnError by rememberUpdatedState(onError)
    val view = remember {
        FramedBarcodeView(context, frame).apply {
            setUseTextureView(true) // a SurfaceView would not be clipped and layered together with Compose
            previewScalingStrategy = CenterCropStrategy() // fills the screen without distortion
            decoderFactory = DefaultDecoderFactory(listOf(BarcodeFormat.QR_CODE))
            addStateListener(object : CameraPreview.StateListener {
                override fun previewSized() = Unit
                override fun previewStarted() = Unit
                override fun previewStopped() = Unit
                override fun cameraClosed() = Unit
                override fun cameraError(error: Exception) = currentOnError()
            })
        }
    }
    AndroidView(factory = { view }, modifier = Modifier.fillMaxSize())
    LaunchedEffect(decoding) {
        if (decoding) view.decodeSingle { result -> result.text?.let { currentOnCode(it) } } else view.stopDecoding()
    }
    // The camera works only while this screen is visible: it is released on Home, on leaving and on rotation.
    LifecycleResumeEffect(view) {
        view.resume()
        onPauseOrDispose { view.pause() }
    }
}

@Composable
private fun PermissionRequest(onResult: (Boolean) -> Unit, onManual: () -> Unit) {
    val context = LocalContext.current
    val activity = LocalActivity.current
    var asked by rememberSaveable { mutableStateOf(false) }
    var blocked by rememberSaveable { mutableStateOf(false) } // Android no longer shows the dialog
    val request = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        blocked = !granted && activity?.shouldShowRequestPermissionRationale(Manifest.permission.CAMERA) == false
        onResult(granted)
    }
    LaunchedEffect(Unit) { if (!asked) { asked = true; request.launch(Manifest.permission.CAMERA) } }

    Box(Modifier.fillMaxSize().windowInsetsPadding(BarsAndCutout).padding(top = 64.dp), contentAlignment = Alignment.Center) {
        Column(
            Modifier.widthIn(max = 420.dp).verticalScroll(rememberScrollState()).padding(24.dp),
            horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Text("Camera access is needed", color = Color.White, style = MaterialTheme.typography.titleLarge, textAlign = TextAlign.Center)
            Text(
                if (blocked) "Allow the camera for IoT Data Mule in the phone settings, or enter the code manually."
                else "The camera is used only to read the QR code of your ESP32. You can also enter the code manually.",
                color = Color.White, textAlign = TextAlign.Center, style = MaterialTheme.typography.bodyLarge,
            )
            Button(modifier = Modifier.heightIn(min = 52.dp), onClick = {
                if (blocked) context.startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", context.packageName, null)))
                else request.launch(Manifest.permission.CAMERA)
            }) { Text(if (blocked) "Open settings" else "Allow camera") }
            TextButton(onClick = onManual) { Text("Enter code manually", color = Color.White) }
        }
    }
}

/** The scanner is dark, the other screens are light. */
@Composable
private fun LightSystemBarIcons() {
    val window = LocalActivity.current?.window ?: return
    DisposableEffect(window) {
        val controller = WindowCompat.getInsetsController(window, window.decorView)
        controller.isAppearanceLightStatusBars = false
        controller.isAppearanceLightNavigationBars = false
        onDispose {
            controller.isAppearanceLightStatusBars = true
            controller.isAppearanceLightNavigationBars = true
        }
    }
}
