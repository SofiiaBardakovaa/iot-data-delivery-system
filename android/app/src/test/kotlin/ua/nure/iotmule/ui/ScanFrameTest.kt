package ua.nure.iotmule.ui

import kotlin.math.abs
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** The frame geometry in dp-like units; insets are left, top, right, bottom. */
class ScanFrameTest {
    private data class Window(val name: String, val width: Int, val height: Int, val insets: List<Int>, val scale: Float)

    private val windows = listOf(
        Window("Xiaomi 13, 1080x2400, gestures", 1080, 2400, listOf(0, 110, 0, 50), 2.75f),
        Window("Xiaomi 13, three buttons", 1080, 2400, listOf(0, 110, 0, 132), 2.75f),
        Window("Xiaomi 13, landscape, cutout on the left", 2400, 1080, listOf(110, 66, 0, 50), 2.75f),
        Window("small phone 720x1280", 720, 1280, listOf(0, 48, 0, 96), 2f),
        Window("small phone, landscape", 1280, 720, listOf(0, 48, 96, 0), 2f),
        Window("tall phone 21:9", 1080, 2520, listOf(0, 90, 0, 60), 2.6f),
        Window("folded outer screen", 904, 2316, listOf(0, 80, 0, 50), 2.6f),
        Window("unfolded screen", 1812, 2176, listOf(0, 90, 0, 50), 2.6f),
        Window("tablet 1600x2560", 1600, 2560, listOf(0, 48, 0, 96), 2f),
        Window("tablet, landscape", 2560, 1600, listOf(0, 48, 0, 96), 2f),
    )

    @Test fun `frame is centred in the usable area and leaves room for the text`() {
        for (w in windows) for (fontScale in listOf(1f, 1.6f)) {
            val (left, top, right, bottom) = w.insets
            val reserve = (72 * w.scale * fontScale).toInt()
            val f = scanFrame(w.width, w.height, left, top, right, bottom, reserve, (320 * w.scale).toInt())
            val name = "${w.name}, font $fontScale: $f"
            assertTrue(name, abs((f.left - left) - (w.width - right - f.right)) <= 1)
            assertTrue(name, abs((f.top - top) - (w.height - bottom - f.bottom)) <= 1)
            assertTrue(name, f.top - top >= reserve && w.height - bottom - f.bottom >= reserve)
            assertTrue(name, f.left >= left && f.right <= w.width - right)
            assertTrue("$name is large enough to aim", f.size >= 100 * w.scale || fontScale > 1f)
            assertTrue(name, f.size > 0)
        }
    }

    @Test fun `tiny windows never give an invalid frame`() {
        val f = scanFrame(600, 400, 0, 50, 0, 50, reserve = 200, maxSize = 900)
        assertEquals(75, f.size)
        assertTrue(f.top >= 50 && f.bottom <= 350)
        assertEquals(0, scanFrame(0, 0, 0, 10, 0, 10, 100, 100).size)
    }
}
