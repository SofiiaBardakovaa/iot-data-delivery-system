package ua.nure.iotmule.ui

import kotlin.math.min

/** Square in window pixels: the same one is drawn on the screen and given to the QR decoder. */
data class ScanFrame(val left: Int, val top: Int, val size: Int) {
    val right get() = left + size
    val bottom get() = top + size
}

/**
 * Centres the frame in the area that is free of system bars and camera cutouts. [reserve] is kept
 * above it for the back button and below it for the instruction, so nothing overlaps the frame.
 */
fun scanFrame(
    width: Int, height: Int,
    insetLeft: Int, insetTop: Int, insetRight: Int, insetBottom: Int,
    reserve: Int, maxSize: Int,
): ScanFrame {
    val usableWidth = (width - insetLeft - insetRight).coerceAtLeast(0)
    val usableHeight = (height - insetTop - insetBottom).coerceAtLeast(0)
    val size = min(min(usableWidth * 3 / 4, usableHeight - 2 * reserve), maxSize)
        // A tiny split-screen window: a small overlap is better than no frame at all.
        .coerceAtLeast(min(usableWidth, usableHeight) / 4)
    return ScanFrame(insetLeft + (usableWidth - size) / 2, insetTop + (usableHeight - size) / 2, size)
}
