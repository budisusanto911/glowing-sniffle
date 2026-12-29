package dev.librarysecurity

import android.os.Build
import android.view.MotionEvent
import android.view.View
import android.view.Window
import android.view.WindowManager

/** Opt-in UI protections. Call on the UI thread before displaying sensitive content. */
object SensitiveUi {
    /** For a sensitive View's onFilterTouchEventForSecurity. Partial occlusion requires API 29. */
    @JvmStatic
    fun isObscured(event: MotionEvent): Boolean {
        val flags = event.flags
        return flags and MotionEvent.FLAG_WINDOW_IS_OBSCURED != 0 ||
            (Build.VERSION.SDK_INT >= 29 && flags and MotionEvent.FLAG_WINDOW_IS_PARTIALLY_OBSCURED != 0)
    }

    /** Apply to a dedicated window and each sensitive action view, e.g. a confirmation button. */
    @JvmStatic
    fun protect(window: Window, actionView: View) {
        window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        actionView.filterTouchesWhenObscured = true
    }
}
