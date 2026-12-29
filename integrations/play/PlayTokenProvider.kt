package dev.librarysecurity.play

import android.content.Context
import android.os.Looper
import com.google.android.gms.tasks.Tasks
import com.google.android.play.core.integrity.IntegrityManagerFactory
import com.google.android.play.core.integrity.StandardIntegrityManager.PrepareIntegrityTokenRequest
import com.google.android.play.core.integrity.StandardIntegrityManager.StandardIntegrityTokenProvider
import com.google.android.play.core.integrity.StandardIntegrityManager.StandardIntegrityTokenRequest
import dev.librarysecurity.IntegrityTokenProvider
import java.util.concurrent.TimeUnit

/** Optional consumer source. Prepare once on a worker thread and reuse across actions. */
class PlayTokenProvider private constructor(
    private val provider: StandardIntegrityTokenProvider,
) : IntegrityTokenProvider {
    override fun requestToken(requestHash: String): String {
        check(Looper.myLooper() != Looper.getMainLooper())
        val request = StandardIntegrityTokenRequest.builder().setRequestHash(requestHash).build()
        return Tasks.await(provider.request(request), 15, TimeUnit.SECONDS).token()
    }

    companion object {
        fun prepare(context: Context, cloudProjectNumber: Long): PlayTokenProvider {
            check(Looper.myLooper() != Looper.getMainLooper())
            require(cloudProjectNumber > 0)
            val manager = IntegrityManagerFactory.createStandard(context.applicationContext)
            val request = PrepareIntegrityTokenRequest.builder()
                .setCloudProjectNumber(cloudProjectNumber)
                .build()
            return PlayTokenProvider(
                Tasks.await(manager.prepareIntegrityToken(request), 60, TimeUnit.SECONDS),
            )
        }
    }
}
