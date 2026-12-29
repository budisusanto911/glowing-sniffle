package dev.librarysecurity

import android.webkit.CookieManager
import android.webkit.WebView
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import java.util.concurrent.FutureTask
import java.util.concurrent.TimeUnit

@RunWith(AndroidJUnit4::class)
class WebViewPolicyDeviceTest {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val policy = WebViewPolicy(setOf("shop.example.org", "help.example.org"), "shop.example.org")
    private val page = "https://shop.example.org/path"
    private val help = "https://help.example.org/"

    private fun <T> onMain(block: () -> T): T {
        val task = FutureTask(block)
        instrumentation.runOnMainSync(task)
        return task.get()
    }

    @Test fun initialNavigationValidatesBeforeCallingWebView() = onMain {
        val loaded = mutableListOf<String>()
        val webView = object : WebView(instrumentation.targetContext) {
            override fun loadUrl(url: String) {
                loaded.add(url) // Record calls without requesting a network resource.
            }
        }
        try {
            listOf(
                "http://shop.example.org/", "https://shop.example.org.invalid",
                "https://shop.example.org:444/", "https://user@shop.example.org/",
                "https://shop.example.org\\@other.example.org/", "https://shop%2eexample.org/",
            ).forEach { assertFalse(policy.loadIfAllowed(webView, it)) }
            assertTrue(policy.loadIfAllowed(webView, page))
            assertEquals(listOf(page), loaded)
        } finally {
            webView.destroy()
        }
    }

    @Test fun cookieIsHostOnlyAndCanBeCleared() {
        fun complete(action: ((Boolean) -> Unit) -> Unit): Boolean {
            val result = java.util.concurrent.ArrayBlockingQueue<Boolean>(1)
            onMain { action { result.offer(it) } }
            return checkNotNull(result.poll(10, TimeUnit.SECONDS))
        }
        fun cookies(url: String) = onMain { CookieManager.getInstance().getCookie(url) }

        try {
            assertFalse(complete { policy.setSessionCookie(help, "fixture", it) })
            assertTrue(complete { policy.setSessionCookie(page, "fixture", it) })
            assertEquals("__Host-Session=fixture", cookies("https://shop.example.org/"))
            assertNull(cookies(help))
            assertNull(cookies("https://sub.shop.example.org/"))
            assertNull(cookies("http://shop.example.org/"))
        } finally {
            assertTrue(complete(policy::clearSessionCookie))
        }
        assertNull(cookies(page))
    }
}
