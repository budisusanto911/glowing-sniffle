package org.example.raspsmoke

import android.app.Activity
import android.os.Bundle
import android.util.Log
import android.widget.Button
import dev.librarysecurity.ActionOutcome
import dev.librarysecurity.AndroidRasp
import dev.librarysecurity.IntegrityAction
import dev.librarysecurity.IntegrityTokenProvider
import dev.librarysecurity.RaspMonitor
import dev.librarysecurity.SensitiveUi
import dev.librarysecurity.WebViewPolicy

class SmokeActivity : Activity() {
    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        val button = Button(this)
        setContentView(button)
        SensitiveUi.protect(window, button)
        check(button.filterTouchesWhenObscured)
        val policy = WebViewPolicy(setOf("shop.example.org"))
        check(policy.allowsNavigation("https://shop.example.org"))
        check(!policy.allowsNavigation("http://shop.example.org"))
        Thread {
            val expected = "org.example.raspsmoke"
            val metrics = RaspMonitor()
            val guard = AndroidRasp(this, expected, setOf("FIXTURE_CERT")).monitoredBy(metrics)
            val wrong = AndroidRasp(this, expected, setOf("00".repeat(32))).monitoredBy(metrics)
            var sent = 0
            val provider = IntegrityTokenProvider { hash ->
                check(hash == "5ed6a9cc8e0bc694ee7b667dab8145bfed2fbabb17f2c506ba986da3020f6258")
                "fixture"
            }
            val operation = "a".repeat(32)
            fun action() = IntegrityAction(operation, "cart.remove", "item-42".toByteArray())
            val send = { id: String, body: ByteArray, token: String ->
                check(id == operation && String(body) == "item-42" && token == "fixture")
                sent += 1
            }
            val first = action()
            check(first.submit(guard, provider, { true }, send) == ActionOutcome.SUBMITTED)
            check(first.submit(guard, provider, { true }, send) == ActionOutcome.ALREADY_ATTEMPTED)
            check(action().submit(wrong, provider, { true }, send) == ActionOutcome.LOCAL_DENIAL)
            check(sent == 1)
            val snapshot = metrics.drain()
            check(snapshot.checks == 3L && snapshot.denied == 1L && snapshot.p95Micros != null)
            check(metrics.snapshot().checks == 0L)
            Log.i("RaspSmoke", "FIXTURE_RUN passed")
            finish()
        }.start()
    }
}
