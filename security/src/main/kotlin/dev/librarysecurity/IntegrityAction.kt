package dev.librarysecurity

import java.security.MessageDigest
import java.util.concurrent.atomic.AtomicBoolean

/** A platform adapter supplies an opaque proof. The backend must verify it. */
fun interface IntegrityTokenProvider {
    fun requestToken(requestHash: String): String?
}

/** Only SUBMITTED means the transport callback returned. It does not imply server approval. */
enum class ActionOutcome {
    SUBMITTED, LOCAL_DENIAL, PROOF_UNAVAILABLE, ALREADY_ATTEMPTED, CANCELLED,
}

/**
 * One attempt for a server-issued operation. Run on a worker thread. Keep the operation ID
 * for status reconciliation if transport fails. Always authorize and deduplicate server-side.
 */
class IntegrityAction(
    private val operationId: String,
    action: String,
    body: ByteArray,
) {
    private val attempted = AtomicBoolean()
    private val payload = body.copyOf()
    val requestHash: String

    init {
        require(Regex("[A-Za-z0-9_-]{22,128}").matches(operationId)) { "Invalid operation ID" }
        require(Regex("[a-z][a-z0-9_.-]{0,63}").matches(action)) { "Invalid action" }
        val digest = MessageDigest.getInstance("SHA-256")
        digest.update("librarysecurity-v1\n$action\n$operationId\n".toByteArray(Charsets.UTF_8))
        requestHash = digest.digest(payload).joinToString("") {
            (it.toInt() and 255).toString(16).padStart(2, '0')
        }
    }

    /**
     * Check local state both before requesting proof and immediately before handing off
     * the bound bytes. Supply isCurrent to cancel after logout or a lifecycle change.
     * Transport exceptions propagate without retry. Use a new attempt for fresh proof.
     */
    fun submit(
        guard: AndroidRasp,
        provider: IntegrityTokenProvider,
        isCurrent: () -> Boolean,
        send: (operationId: String, body: ByteArray, token: String) -> Unit,
    ): ActionOutcome {
        if (!attempted.compareAndSet(false, true)) return ActionOutcome.ALREADY_ATTEMPTED
        if (!isCurrent()) return ActionOutcome.CANCELLED
        if (!guard.check().allowed) return ActionOutcome.LOCAL_DENIAL
        val proof = try {
            provider.requestToken(requestHash)
        } catch (_: InterruptedException) {
            Thread.currentThread().interrupt()
            return ActionOutcome.CANCELLED
        } catch (_: java.util.concurrent.CancellationException) {
            return ActionOutcome.CANCELLED
        } catch (_: Exception) {
            return ActionOutcome.PROOF_UNAVAILABLE
        }
        if (proof.isNullOrBlank()) return ActionOutcome.PROOF_UNAVAILABLE
        if (!guard.check().allowed) return ActionOutcome.LOCAL_DENIAL
        if (Thread.currentThread().isInterrupted || !isCurrent()) return ActionOutcome.CANCELLED
        send(operationId, payload.copyOf(), proof)
        return ActionOutcome.SUBMITTED
    }
}
