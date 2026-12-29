package dev.librarysecurity

import android.app.Dialog
import android.content.pm.ApplicationInfo
import android.os.Build
import android.view.InputDevice
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import java.util.concurrent.FutureTask

@RunWith(AndroidJUnit4::class)
class AndroidRaspDeviceTest {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val app = instrumentation.targetContext

    @Test fun filtersSyntheticTouchFlagsIncludingPartialOcclusion() {
        fun blocked(flags: Int): Boolean {
            val event = MotionEvent.obtain(
                0L, 1L, MotionEvent.ACTION_DOWN, 1,
                arrayOf(MotionEvent.PointerProperties().apply { id = 0 }),
                arrayOf(MotionEvent.PointerCoords()), 0, 0, 1f, 1f,
                0, 0, InputDevice.SOURCE_TOUCHSCREEN, flags,
            )
            return try {
                SensitiveUi.isObscured(event)
            } finally {
                event.recycle()
            }
        }
        assertFalse(blocked(0))
        assertTrue(blocked(MotionEvent.FLAG_WINDOW_IS_OBSCURED))
        if (Build.VERSION.SDK_INT >= 29) {
            assertTrue(blocked(MotionEvent.FLAG_WINDOW_IS_PARTIALLY_OBSCURED))
        }
    }

    @Test fun platformReportsTheTestApkAndDeniesAnUnknownSigner() {
        val guard = AndroidRasp(app, "org.example.other", setOf("00".repeat(32)))
        val report = guard.runIfAllowed { error("An untrusted APK ran the action") }
        assertFalse(report.allowed)
        assertTrue(RaspFinding.SIGNER_MISMATCH in report.findings)
        assertTrue(RaspFinding.PACKAGE_MISMATCH in report.findings)
        if (app.applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE != 0) {
            assertTrue(RaspFinding.DEBUGGABLE_BUILD in report.findings)
        }
    }

    @Test fun appliesWindowAndTouchProtection() {
        val task = FutureTask {
            val window = requireNotNull(Dialog(app).window)
            val button = View(app)
            SensitiveUi.protect(window, button)
            assertTrue(window.attributes.flags and WindowManager.LayoutParams.FLAG_SECURE != 0)
            assertTrue(button.filterTouchesWhenObscured)
        }
        instrumentation.runOnMainSync(task)
        task.get()
    }
}
