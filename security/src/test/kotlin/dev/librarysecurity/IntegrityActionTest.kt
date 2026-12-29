package dev.librarysecurity

import java.util.concurrent.Executors
import java.util.concurrent.TimeoutException
import java.util.concurrent.atomic.AtomicInteger
import org.junit.Assert.*
import org.junit.Test

class IntegrityActionTest {
    private val id = "a".repeat(32)
    private val bytes = "item-42".toByteArray()
    private val signer = "12".repeat(32)
    private var state = RuntimeEvidence("org.example.shop", setOf(signer), false, false, false, false)
    private val guard = AndroidRasp("org.example.shop", setOf(signer)) { state }
    private val action = IntegrityAction(id, "cart.remove", bytes)
    private val reject: (String, ByteArray, String) -> Unit = { _, _, _ -> error("must not send") }

    @Test fun rotationUsesOnlyCurrentCertificate() {
        val previous = "34".repeat(32)
        val history = arrayOf(previous, signer)
        state = state.copy(currentSigners = activeSigners(false, history).toSet())
        assertTrue(guard.check().allowed)
        assertFalse(AndroidRasp("org.example.shop", setOf(previous)) { state }.check().allowed)
        assertEquals(history.toList(), activeSigners(true, history))
        assertTrue(activeSigners(true, arrayOf(signer)).isEmpty())
        assertTrue(activeSigners<String>(false, null).isEmpty())
    }

    @Test fun matchesServerVectorAndFreezesBytes() {
        bytes.fill(0)
        val result = action.submit(guard, { hash ->
            assertEquals("5ed6a9cc8e0bc694ee7b667dab8145bfed2fbabb17f2c506ba986da3020f6258", hash)
            "proof"
        }, { true }) { operation, payload, proof ->
            assertEquals(id, operation)
            assertArrayEquals("item-42".toByteArray(), payload)
            assertEquals("proof", proof)
        }
        assertEquals(ActionOutcome.SUBMITTED, result)
    }

    @Test fun malformedOrAmbiguousHeadersAreRejected() {
        assertThrows(IllegalArgumentException::class.java) { IntegrityAction("short", "remove", bytes) }
        assertThrows(IllegalArgumentException::class.java) { IntegrityAction(id, "a\nb", bytes) }
        assertNotEquals(action.requestHash, IntegrityAction(id, "cart.add", bytes).requestHash)
        assertNotEquals(action.requestHash, IntegrityAction(id + "b", "cart.remove", bytes).requestHash)
    }

    @Test fun blockedBeforeProviderIsCalled() {
        state = state.copy(debuggable = true)
        assertEquals(ActionOutcome.LOCAL_DENIAL, action.submit(guard, { throw AssertionError() }, { true }, reject))
    }

    @Test fun checksAgainAfterWaitingForProof() {
        val result = action.submit(guard, {
            state = state.copy(testOnly = true)
            "proof"
        }, { true }, reject)
        assertEquals(ActionOutcome.LOCAL_DENIAL, result)
    }

    @Test fun logoutWhileWaitingCancels() {
        var current = true
        val result = action.submit(guard, { current = false; "proof" }, { current }, reject)
        assertEquals(ActionOutcome.CANCELLED, result)
    }

    @Test fun proofFailureNeverFallsBackToUnverifiedTransport() {
        listOf<IntegrityTokenProvider>(
            IntegrityTokenProvider { null }, IntegrityTokenProvider { "  " },
            IntegrityTokenProvider { throw TimeoutException() },
        ).forEach { provider ->
            val next = IntegrityAction(id, "cart.remove", bytes)
            assertEquals(ActionOutcome.PROOF_UNAVAILABLE, next.submit(guard, provider, { true }, reject))
        }
    }

    @Test fun transportFailureIsNotRetried() {
        assertThrows(IllegalStateException::class.java) {
            action.submit(guard, { "proof" }, { true }) { _, _, _ -> error("transport") }
        }
        assertEquals(ActionOutcome.ALREADY_ATTEMPTED, action.submit(guard, { "proof" }, { true }, reject))
    }

    @Test fun concurrentSubmissionsHaveOneWinner() {
        val calls = AtomicInteger()
        val pool = Executors.newFixedThreadPool(4)
        try {
            val futures = (1..8).map {
                pool.submit<ActionOutcome> {
                    action.submit(guard, { "proof" }, { true }) { _, _, _ -> calls.incrementAndGet() }
                }
            }
            assertEquals(1, futures.count { it.get() == ActionOutcome.SUBMITTED })
            assertEquals(1, calls.get())
        } finally {
            pool.shutdownNow()
        }
    }
}
