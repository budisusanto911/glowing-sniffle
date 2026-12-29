package dev.librarysecurity

import android.content.Context
import android.content.pm.ApplicationInfo
import android.content.pm.PackageManager
import android.os.Build
import android.os.Debug
import android.security.NetworkSecurityPolicy
import java.security.MessageDigest
import java.util.Collections
import java.util.Locale

/** Local evidence which prevents a guarded operation. Contains no identifiers or secrets. */
enum class RaspFinding {
    PACKAGE_MISMATCH,
    SIGNER_MISMATCH,
    SIGNER_UNAVAILABLE,
    DEBUGGABLE_BUILD,
    TEST_ONLY_BUILD,
    DEBUGGER_ATTACHED,
    CLEARTEXT_PERMITTED,
    CHECK_UNAVAILABLE,
}

/** A point-in-time local decision. Server authorization is still required. */
class RaspReport internal constructor(findings: Set<RaspFinding>) {
    val findings: Set<RaspFinding> = Collections.unmodifiableSet(findings.toSet())
    val allowed: Boolean get() = findings.isEmpty()
}

/**
 * Runtime protection for the calling Android application.
 * Supply trusted build metadata independently of the installed APK. The expected set
 * must match all current APK signers exactly. Colons in SHA-256 fingerprints are optional.
 */
class AndroidRasp private constructor(
    private val expectedPackageName: String,
    expectedSignerSha256: Set<String>,
    private val inspect: () -> RuntimeEvidence,
    private val monitor: RaspMonitor?,
) {
    internal constructor(
        expectedPackageName: String,
        expectedSignerSha256: Set<String>,
        inspect: () -> RuntimeEvidence,
    ) : this(expectedPackageName, expectedSignerSha256, inspect, null)

    constructor(
        context: Context,
        expectedPackageName: String,
        expectedSignerSha256: Set<String>,
    ) : this(expectedPackageName, expectedSignerSha256, applicationProbe(context))

    /** Return a guard with the same policy and opt-in local measurement. */
    fun monitoredBy(monitor: RaspMonitor): AndroidRasp =
        AndroidRasp(expectedPackageName, expectedSigners, inspect, monitor)

    private val expectedSigners = expectedSignerSha256.mapTo(mutableSetOf()) { fingerprint ->
        require(FINGERPRINT.matches(fingerprint)) { "Invalid SHA-256 certificate fingerprint" }
        fingerprint.replace(":", "").lowercase(Locale.ROOT)
    }

    init {
        require(expectedPackageName.isNotBlank() && expectedPackageName == expectedPackageName.trim()) {
            "An expected application ID is required"
        }
        require(expectedSigners.isNotEmpty()) { "Provide the current signing certificate fingerprints" }
    }

    /** Reads fresh package metadata. Prefer a worker thread, especially before a transaction. */
    fun check(): RaspReport {
        val measurements = monitor ?: return inspectReport()
        val started = System.nanoTime()
        val report = inspectReport()
        measurements.record(report, System.nanoTime() - started)
        return report
    }

    private fun inspectReport(): RaspReport {
        val state = try {
            inspect()
        } catch (_: PackageManager.NameNotFoundException) {
            return RaspReport(setOf(RaspFinding.CHECK_UNAVAILABLE))
        } catch (_: RuntimeException) {
            // Includes SecurityException and errors while reading platform services.
            return RaspReport(setOf(RaspFinding.CHECK_UNAVAILABLE))
        }
        val findings = mutableSetOf<RaspFinding>()
        if (state.packageName != expectedPackageName) findings += RaspFinding.PACKAGE_MISMATCH
        when {
            state.currentSigners.isEmpty() -> findings += RaspFinding.SIGNER_UNAVAILABLE
            state.currentSigners != expectedSigners -> findings += RaspFinding.SIGNER_MISMATCH
        }
        if (state.debuggable) findings += RaspFinding.DEBUGGABLE_BUILD
        if (state.testOnly) findings += RaspFinding.TEST_ONLY_BUILD
        if (state.debuggerAttached) findings += RaspFinding.DEBUGGER_ATTACHED
        if (state.cleartextPermitted) findings += RaspFinding.CLEARTEXT_PERMITTED
        return RaspReport(findings)
    }

    /** Recheck immediately and run the operation once on the caller thread only if allowed. */
    fun runIfAllowed(action: () -> Unit): RaspReport {
        val report = check()
        if (report.allowed) action()
        return report
    }

    private companion object {
        val FINGERPRINT = Regex("(?:[0-9a-fA-F]{64}|(?:[0-9a-fA-F]{2}:){31}[0-9a-fA-F]{2})")
    }
}

internal data class RuntimeEvidence(
    val packageName: String,
    val currentSigners: Set<String>,
    val debuggable: Boolean,
    val testOnly: Boolean,
    val debuggerAttached: Boolean,
    val cleartextPermitted: Boolean,
)

private fun applicationProbe(context: Context): () -> RuntimeEvidence {
    val app = requireNotNull(context.applicationContext) { "Application context required" }
    return {
        val flags = app.applicationInfo.flags
        RuntimeEvidence(
            packageName = app.packageName,
            currentSigners = currentSigners(app),
            debuggable = flags and ApplicationInfo.FLAG_DEBUGGABLE != 0,
            testOnly = flags and ApplicationInfo.FLAG_TEST_ONLY != 0,
            debuggerAttached = Debug.isDebuggerConnected(),
            cleartextPermitted = NetworkSecurityPolicy.getInstance().isCleartextTrafficPermitted,
        )
    }
}

@Suppress("DEPRECATION")
private fun currentSigners(app: Context): Set<String> {
    val manager = app.packageManager
    val signatures = if (Build.VERSION.SDK_INT >= 28) {
        val info = manager.getPackageInfo(app.packageName, PackageManager.GET_SIGNING_CERTIFICATES)
            .signingInfo ?: return emptySet()
        val multiple = info.hasMultipleSigners()
        activeSigners(multiple, if (multiple) info.apkContentsSigners else info.signingCertificateHistory)
    } else {
        manager.getPackageInfo(app.packageName, PackageManager.GET_SIGNATURES)
            .signatures?.toList().orEmpty()
    }
    val sha256 = MessageDigest.getInstance("SHA-256")
    return signatures.mapTo(mutableSetOf()) { signature ->
        sha256.digest(signature.toByteArray()).joinToString("") { byte ->
            (byte.toInt() and 0xff).toString(16).padStart(2, '0')
        }
    }
}

// Android returns rotation history oldest first, or all simultaneous signers.
internal fun <T : Any> activeSigners(multiple: Boolean, entries: Array<T>?): List<T> = when {
    entries.isNullOrEmpty() -> emptyList()
    multiple && entries.size < 2 -> emptyList()
    multiple -> entries.toList()
    else -> listOf(entries.last())
}
