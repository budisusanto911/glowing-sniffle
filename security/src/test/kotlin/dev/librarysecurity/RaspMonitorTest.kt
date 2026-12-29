package dev.librarysecurity

import java.util.concurrent.Executors
import org.junit.Assert.*
import org.junit.Test

class RaspMonitorTest {
    private val monitor = RaspMonitor()
    private val signer = "12".repeat(32)
    private var state = RuntimeEvidence("org.example.shop", setOf(signer), false, false, false, false)
    private val original = AndroidRasp("org.example.shop", setOf(signer)) { state }
    private val guard = original.monitoredBy(monitor)

    @Test fun countsDecisionsAndFindingsSeparately() {
        original.check()
        assertNull(monitor.snapshot().p95Micros)
        var sent = 0
        guard.runIfAllowed { sent++ }
        state = state.copy(debuggable = true, cleartextPermitted = true)
        guard.runIfAllowed { sent++ }
        assertEquals(1, sent)
        val snapshot = monitor.drain()
        assertEquals(2L, snapshot.checks)
        assertEquals(1L, snapshot.denied)
        assertEquals(mapOf(RaspFinding.DEBUGGABLE_BUILD to 1L, RaspFinding.CLEARTEXT_PERMITTED to 1L),
            snapshot.findings)
        assertEquals(0L, monitor.snapshot().checks)
        assertTrue(monitor.snapshot().findings.isEmpty())
        assertNull(monitor.snapshot().p95Micros)
    }

    @Test fun failedInspectionIsRecordedAndStillBlocks() {
        val broken = AndroidRasp("org.example.shop", setOf(signer)) { throw SecurityException() }
        broken.monitoredBy(monitor).runIfAllowed { error("must not run") }
        assertEquals(mapOf(RaspFinding.CHECK_UNAVAILABLE to 1L), monitor.snapshot().findings)
    }

    @Test fun nearestRankUsesBoundedRollingWindow() {
        val report = RaspReport(emptySet())
        repeat(20) { monitor.record(report, (it + 1L) * 1000) }
        assertEquals(19L, monitor.snapshot().p95Micros)
        repeat(256) { monitor.record(report, 7000) }
        val sample = monitor.snapshot()
        assertEquals(276L, sample.checks)
        assertEquals(256, sample.latencySamples)
        assertEquals(7L, sample.p95Micros)
    }

    @Test fun concurrentChecksAndDrainsDoNotLoseCounts() {
        val pool = Executors.newFixedThreadPool(4)
        try {
            val results = (1..4).map {
                pool.submit<Long> {
                    repeat(50) { assertTrue(guard.check().allowed) }
                    monitor.drain().checks
                }
            }
            assertEquals(200L, results.sumOf { it.get() } + monitor.drain().checks)
        } finally {
            pool.shutdownNow()
        }
    }
}
