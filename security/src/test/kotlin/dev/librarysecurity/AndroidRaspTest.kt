package dev.librarysecurity

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test

class AndroidRaspTest {
    private val packageName = "org.example.shop"
    private val signer = "ab".repeat(32)
    private val other = "12".repeat(32)
    private val clean = RuntimeEvidence(
        packageName = packageName,
        currentSigners = setOf(signer),
        debuggable = false,
        testOnly = false,
        debuggerAttached = false,
        cleartextPermitted = false,
    )

    @Test fun healthyBuildRunsTheActionExactlyOnce() {
        val fingerprint = List(32) { "AB" }.joinToString(":")
        val guard = AndroidRasp(packageName, setOf(fingerprint)) { clean }
        var calls = 0
        val report = guard.runIfAllowed { calls++ }
        assertTrue(report.allowed)
        assertTrue(report.findings.isEmpty())
        assertEquals(1, calls)
    }

    @Test fun eachFindingBlocksTheSensitiveOperation() {
        listOf(
            clean.copy(packageName = "org.example.test") to RaspFinding.PACKAGE_MISMATCH,
            clean.copy(currentSigners = setOf(other)) to RaspFinding.SIGNER_MISMATCH,
            clean.copy(currentSigners = emptySet()) to RaspFinding.SIGNER_UNAVAILABLE,
            clean.copy(debuggable = true) to RaspFinding.DEBUGGABLE_BUILD,
            clean.copy(testOnly = true) to RaspFinding.TEST_ONLY_BUILD,
            clean.copy(debuggerAttached = true) to RaspFinding.DEBUGGER_ATTACHED,
            clean.copy(cleartextPermitted = true) to RaspFinding.CLEARTEXT_PERMITTED,
        ).forEach { (evidence, expected) ->
            val guard = AndroidRasp(packageName, setOf(signer)) { evidence }
            val report = guard.runIfAllowed { error("Unexpected action") }
            assertFalse(report.allowed)
            assertEquals(setOf(expected), report.findings)
        }
    }

    @Test fun runtimeChecksAreRepeatedForEachOperation() {
        var state = clean
        var calls = 0
        val guard = AndroidRasp(packageName, setOf(signer)) { state }
        guard.runIfAllowed { calls++ }
        state = clean.copy(debuggable = true, debuggerAttached = true)
        val blocked = guard.runIfAllowed { calls++ }
        assertEquals(setOf(RaspFinding.DEBUGGABLE_BUILD, RaspFinding.DEBUGGER_ATTACHED), blocked.findings)
        assertEquals(1, calls)
    }

    @Test fun unavailableServicesFailClosed() {
        val guard = AndroidRasp(packageName, setOf(signer)) { throw SecurityException() }
        val report = guard.runIfAllowed { error("Unexpected action") }
        assertEquals(setOf(RaspFinding.CHECK_UNAVAILABLE), report.findings)
        assertFalse(report.allowed)
    }

    @Test fun actionFailuresAreNotSwallowedOrRetried() {
        val guard = AndroidRasp(packageName, setOf(signer)) { clean }
        var calls = 0
        assertThrows(IllegalStateException::class.java) {
            guard.runIfAllowed {
                calls++
                error("Failure in consumer")
            }
        }
        assertEquals(1, calls)
    }

    @Test fun requiresTheEntireSignerSetAndSnapshotsConfiguration() {
        val expected = mutableSetOf(signer, other)
        var state = clean
        val guard = AndroidRasp(packageName, expected) { state }
        expected.remove(other)
        assertFalse(guard.check().allowed)
        state = clean.copy(currentSigners = setOf(other, signer))
        assertTrue(guard.check().allowed)
        state = clean.copy(currentSigners = setOf(signer, other, "cc".repeat(32)))
        assertFalse(guard.check().allowed)
    }

    @Test fun rejectsEmptyOrMalformedConfiguration() {
        listOf("", "xx".repeat(32), "ab".repeat(20), signer + ":", "ab:cd").forEach { bad ->
            assertThrows(IllegalArgumentException::class.java) {
                AndroidRasp(packageName, setOf(bad)) { clean }
            }
        }
        assertThrows(IllegalArgumentException::class.java) { AndroidRasp(packageName, emptySet()) { clean } }
        assertThrows(IllegalArgumentException::class.java) { AndroidRasp("", setOf(signer)) { clean } }
    }
}
