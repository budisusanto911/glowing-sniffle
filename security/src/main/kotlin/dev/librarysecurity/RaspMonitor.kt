package dev.librarysecurity

import java.util.Collections
import java.util.EnumMap

/** Aggregate check counts since construction or the last drain. No event identifiers. */
class RaspMetrics internal constructor(
    val checks: Long,
    val denied: Long,
    val findings: Map<RaspFinding, Long>,
    val latencySamples: Int,
    val p95Micros: Long?,
)

/**
 * Thread-safe, in-memory metrics. No disk, network, application callbacks or raw inputs.
 * Counts individual checks, including both checks in a successful IntegrityAction.
 */
class RaspMonitor {
    private val counts = EnumMap<RaspFinding, Long>(RaspFinding::class.java)
    private val micros = LongArray(256)
    private var checks = 0L
    private var denied = 0L

    @Synchronized
    internal fun record(report: RaspReport, elapsedNanos: Long) {
        micros[(checks % micros.size).toInt()] = elapsedNanos.coerceAtLeast(0) / 1000
        checks++
        if (!report.allowed) denied++
        for (finding in report.findings) {
            counts[finding] = (counts[finding] ?: 0L) + 1
        }
    }

    /** p95 uses nearest rank over the latest 256 local check durations at most. */
    @Synchronized
    fun snapshot(): RaspMetrics {
        val size = minOf(checks, micros.size.toLong()).toInt()
        val p95 = if (size == 0) null else {
            val samples = micros.copyOf(size)
            samples.sort()
            samples[(size * 95 - 1) / 100]
        }
        return RaspMetrics(checks, denied, Collections.unmodifiableMap(EnumMap(counts)), size, p95)
    }

    /** Atomically snapshot and clear, for example at the end of a test window. */
    @Synchronized
    fun drain(): RaspMetrics {
        val result = snapshot()
        checks = 0
        denied = 0
        counts.clear()
        micros.fill(0)
        return result
    }
}
