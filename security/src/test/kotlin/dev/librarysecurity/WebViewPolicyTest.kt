package dev.librarysecurity

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test

class WebViewPolicyTest {
    private val hosts = setOf("shop.example.org", "help.example.org")
    private val page = "https://shop.example.org/cart"
    private val opaque = "fixture_A-123"
    private val writes = mutableListOf<Pair<String, String>>()
    private var callback: ((Boolean) -> Unit)? = null
    private val policy = WebViewPolicy(hosts, "SHOP.example.org") { origin, cookie, done ->
        writes += origin to cookie
        callback = done
    }

    @Test fun exactHostsUseHttpsAndTheStandardPort() {
        listOf(
            "https://shop.example.org", "HTTPS://SHOP.Example.ORG:443/cart",
            "https://help.example.org/search?q=a%20b#info", "$page?next=https://other.example.org",
        ).forEach { assertTrue(it, policy.allowsNavigation(it)) }
    }

    @Test fun invalidOrAmbiguousUrlsCannotNavigateOrWriteCookies() {
        assertFalse(policy.allowsNavigation(null))
        listOf(
            "", "about:blank", "/cart", "//shop.example.org", "https:shop.example.org",
            "http://shop.example.org", "file://shop.example.org/", "content://shop.example.org",
            "javascript:void(0)", "data:text/plain,hello", "https:///shop.example.org",
            "https://shop.example.org.invalid", "https://myshop.example.org",
            "https://other.shop.example.org", "https://shop.example.org.",
            "https://shop.example.org@other.example.org", "https://user@shop.example.org",
            "https://@shop.example.org", "https://shop.example.org:444",
            "https://shop.example.org:0443", "https://shop.example.org:",
            "https://shop%2eexample.org/", "https://shop.example.org%40other.example.org/",
            "https://shop.example.org\\@other.example.org", "https://shop。example.org",
            "https://[::1]/", "https://127.0.0.1/", " $page", "$page\n", "$page\u0000",
            "$page%zz", "https://other.example.org/?host=shop.example.org",
        ).forEach { url ->
            assertFalse(url, policy.allowsNavigation(url))
            val results = mutableListOf<Boolean>()
            policy.setSessionCookie(url, opaque) { results.add(it) }
            assertEquals(url, listOf(false), results)
        }
        assertTrue(writes.isEmpty())
    }

    @Test fun invalidConfigurationFailsAtConstruction() {
        listOf(
            "", " ", "*", "*.example.org", ".example.org", "example..org", "example.org.",
            "https://shop.example.org", "shop.example.org:443", "shop.example.org/path",
            "localhost", "-bad.example.org", "bad-.example.org", "bad_name.example.org",
            "127.0.0.1", "0x7f.0x1", "[::1]", "éxample.org", "a".repeat(64) + ".org",
        ).forEach { host ->
            assertThrows(IllegalArgumentException::class.java) { WebViewPolicy(setOf(host)) }
        }
        assertThrows(IllegalArgumentException::class.java) { WebViewPolicy(emptySet()) }
        assertThrows(IllegalArgumentException::class.java) { WebViewPolicy(hosts, "other.example.org") }
    }

    @Test fun changesToInputSetDoNotExpandTrust() {
        val input = hosts.toMutableSet()
        val snapshot = WebViewPolicy(input)
        input.clear()
        input.add("other.example.org")
        assertTrue(snapshot.allowsNavigation(page))
        assertFalse(snapshot.allowsNavigation("https://other.example.org"))
    }

    @Test fun sessionIsDisabledByDefaultEvenForAllowedNavigation() {
        val navigationOnly = WebViewPolicy(hosts)
        val results = mutableListOf<Boolean>()
        navigationOnly.setSessionCookie(page, opaque) { results.add(it) }
        navigationOnly.clearSessionCookie { results.add(it) }
        assertEquals(listOf(false, false), results)
    }

    @Test fun navigationHostDoesNotInheritCookiePermission() {
        val help = "https://help.example.org/"
        assertTrue(policy.allowsNavigation(help))
        var result: Boolean? = null
        policy.setSessionCookie(help, opaque) { result = it }
        assertEquals(false, result)
        assertTrue(writes.isEmpty())
    }

    @Test fun cookieAttributesAndOriginAreFixedAndCompletionIsAsynchronous() {
        var result: Boolean? = null
        policy.setSessionCookie("https://Shop.Example.org:443/path?q=example#top", opaque) { result = it }
        assertEquals(
            "https://shop.example.org/" to
                "__Host-Session=fixture_A-123; Path=/; Secure; HttpOnly; SameSite=Strict",
            writes.single(),
        )
        assertNull(result)
        checkNotNull(callback)(true)
        assertEquals(true, result)
    }

    @Test fun aFailedWriteDoesNotReportSuccess() {
        val results = mutableListOf<Boolean>()
        policy.setSessionCookie(page, opaque) { results.add(it) }
        checkNotNull(callback)(false)
        assertEquals(listOf(false), results)
    }

    @Test fun invalidCookieValuesAreNeverWritten() {
        listOf(
            "", "bad; Domain=example.org", "a\r\nb", "a=b", "a b", "part.part.part", "a".repeat(3801),
        ).forEach { value ->
            var result: Boolean? = null
            policy.setSessionCookie(page, value) { result = it }
            assertEquals(false, result)
        }
        assertTrue(writes.isEmpty())
    }

    @Test fun logoutOnlyExpiresTheConfiguredCookie() {
        var result: Boolean? = null
        policy.clearSessionCookie { result = it }
        assertEquals(
            "https://shop.example.org/" to
                "__Host-Session=; Max-Age=0; Path=/; Secure; HttpOnly; SameSite=Strict",
            writes.single(),
        )
        checkNotNull(callback)(true)
        assertEquals(true, result)
    }

    @Test fun logoutWaitsForPendingWriteAndCancelsItsNavigation() {
        val results = mutableListOf<String>()
        policy.setSessionCookie(page, opaque) { results += "login=$it" }
        policy.clearSessionCookie { results += "logout=$it" }
        policy.clearSessionCookie { results += "repeat=$it" }
        assertEquals(1, writes.size)
        checkNotNull(callback)(true)
        assertEquals(listOf("login=false"), results)
        assertTrue(writes.last().second.contains("Max-Age=0"))
        policy.setSessionCookie(page, "second") { results += "busy=$it" }
        assertEquals(2, writes.size)
        checkNotNull(callback)(true)
        assertEquals(listOf("login=false", "busy=false", "logout=true", "repeat=true"), results)
        policy.setSessionCookie(page, "second") { results += "next=$it" }
        checkNotNull(callback)(true)
        assertEquals("next=true", results.last())
    }

    @Test fun cookieManagerUnavailableDoesNotLeavePendingState() {
        var attempts = 0
        val unavailable = WebViewPolicy(hosts, "shop.example.org") { _, _, _ ->
            attempts++
            throw IllegalStateException()
        }
        val results = mutableListOf<Boolean>()
        unavailable.setSessionCookie(page, opaque) { results += it }
        unavailable.clearSessionCookie { results += it }
        assertEquals(2, attempts)
        assertEquals(listOf(false, false), results)
    }
}
