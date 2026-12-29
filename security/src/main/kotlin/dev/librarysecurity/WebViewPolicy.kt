package dev.librarysecurity

import android.webkit.CookieManager
import android.webkit.WebView
import java.net.URI
import java.net.URISyntaxException
import java.util.Locale

/**
 * Exact HTTPS destinations for a trusted WebView. Configure DNS names from app-owned
 * constants. Only [sessionHost] can receive the optional web session cookie.
 */
class WebViewPolicy internal constructor(
    navigationHosts: Set<String>,
    sessionHost: String?,
    private val writeCookie: (String, String, (Boolean) -> Unit) -> Unit,
) {
    constructor(navigationHosts: Set<String>, sessionHost: String? = null) : this(
        navigationHosts,
        sessionHost,
        { origin, cookie, callback ->
            CookieManager.getInstance().setCookie(origin, cookie) { callback(it == true) }
        },
    )

    private val hosts = navigationHosts.mapTo(mutableSetOf(), ::configuredHost)
    private val session = sessionHost?.let(::configuredHost)
    // Confined to the WebView thread. Use one instance for the entire login/logout flow.
    private var writing = false
    private val pendingLogout = mutableListOf<(Boolean) -> Unit>()

    init {
        require(hosts.isNotEmpty()) { "At least one navigation host is required" }
        require(session == null || session in hosts) { "Session host must be a navigation host" }
    }

    /** Check the exact, unmodified URL on each navigation, including redirects. */
    fun allowsNavigation(url: String?): Boolean = trustedHost(url) != null

    /** Call on the WebView thread. True means loadUrl was called, not that the page loaded. */
    fun loadIfAllowed(webView: WebView, url: String): Boolean {
        if (!allowsNavigation(url)) return false
        webView.loadUrl(url)
        return true
    }

    /**
     * Optional bridge for a short-lived opaque web session issued by the backend.
     * Call on the WebView thread. A rejected input completes immediately with false.
     * Wait for success before loading the same URL. Prefer server-issued Set-Cookie.
     */
    fun setSessionCookie(url: String, value: String, onComplete: (Boolean) -> Unit) {
        if (session == null || writing || pendingLogout.isNotEmpty() ||
            trustedHost(url) != session || !SESSION_VALUE.matches(value)
        ) {
            onComplete(false)
            return
        }
        // The cookie destination never comes from the URL's path, query or fragment.
        writing = true
        dispatch("https://$session/", "$COOKIE_NAME=$value$ATTRIBUTES") { ok ->
            writing = false
            if (pendingLogout.isEmpty()) {
                onComplete(ok)
            } else {
                // Suppress stale navigation, then expire after the last write finishes.
                try {
                    onComplete(false)
                } finally {
                    expire(session)
                }
            }
        }
    }

    /** Expire just this host's web cookie. Also revoke the session on the server. */
    fun clearSessionCookie(onComplete: (Boolean) -> Unit) {
        if (session == null) {
            onComplete(false)
            return
        }
        pendingLogout.add(onComplete)
        if (!writing && pendingLogout.size == 1) expire(session)
    }

    private fun expire(host: String) {
        dispatch("https://$host/", "$COOKIE_NAME=; Max-Age=0$ATTRIBUTES") { ok ->
            val callbacks = pendingLogout.toList()
            pendingLogout.clear()
            callbacks.forEach { it(ok) }
        }
    }

    private fun dispatch(origin: String, cookie: String, done: (Boolean) -> Unit) {
        var completed = false
        try {
            writeCookie(origin, cookie) { ok ->
                if (!completed) {
                    completed = true
                    done(ok)
                }
            }
        } catch (failure: RuntimeException) {
            if (completed) throw failure
            completed = true
            done(false)
        }
    }

    private fun trustedHost(url: String?): String? {
        if (url.isNullOrEmpty() || url.any { it == '\\' || it.isISOControl() || it.isWhitespace() }) {
            return null
        }
        val uri = try {
            URI(url)
        } catch (_: URISyntaxException) {
            return null
        }
        if (!"https".equals(uri.scheme, ignoreCase = true)) return null
        val host = uri.host ?: return null
        // Reject userinfo, escapes, empty ports and other ambiguous authorities across parsers.
        val authority = uri.rawAuthority ?: return null
        if (authority != host && authority != "$host:443") return null
        if (host.any { it.code > 127 }) return null
        return host.lowercase(Locale.ROOT).takeIf { it in hosts }
    }

    private companion object {
        const val COOKIE_NAME = "__Host-Session"
        const val ATTRIBUTES = "; Path=/; Secure; HttpOnly; SameSite=Strict"
        val SESSION_VALUE = Regex("[A-Za-z0-9_-]{1,3800}")
        val DNS_LABEL = Regex("[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?")

        fun configuredHost(host: String): String {
            val labels = host.split('.')
            require(
                host.length <= 253 && labels.size >= 2 &&
                    labels.all(DNS_LABEL::matches) && labels.last().first().isLetter(),
            ) { "Expected an exact ASCII DNS name without scheme, wildcard or port" }
            return host.lowercase(Locale.ROOT)
        }
    }
}
