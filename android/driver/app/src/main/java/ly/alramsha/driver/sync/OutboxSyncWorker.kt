package ly.alramsha.driver.sync

import android.content.Context
import androidx.work.CoroutineWorker
import androidx.work.WorkerParameters
import com.google.gson.Gson
import com.google.gson.JsonObject
import ly.alramsha.driver.DriverApplication
import ly.alramsha.driver.data.local.CipherText
import java.io.IOException

class OutboxSyncWorker(
    context: Context,
    parameters: WorkerParameters,
) : CoroutineWorker(context, parameters) {
    override suspend fun doWork(): Result {
        val container = (applicationContext as DriverApplication).container
        val token = container.crypto.readToken() ?: return Result.success()
        val dao = container.database.offlineDao()
        val gson = Gson()

        for (operation in dao.pendingInOrder()) {
            val clearText = try {
                container.crypto.decryptOutbox(CipherText(operation.payloadIv, operation.payloadCipherText))
            } catch (_: Exception) {
                dao.markConflict(operation.sequence, "encrypted_operation_unavailable")
                return Result.success()
            }
            val payload = runCatching { gson.fromJson(clearText, JsonObject::class.java) }
                .getOrElse {
                    dao.markConflict(operation.sequence, "invalid_local_operation")
                    return Result.success()
                }
            val headers = mapOf(
                "Authorization" to "Bearer $token",
                "X-Client-Event-ID" to operation.eventId,
                "X-Client-Device-ID" to operation.deviceId,
                "X-Client-Sequence" to operation.sequence.toString(),
                "X-Client-Time" to operation.clientTime,
                "X-Client-Schema-Version" to "1",
            )
            val response = try {
                container.api.syncOperation(operation.apiPath, headers, payload)
            } catch (_: IOException) {
                return Result.retry()
            } catch (_: Exception) {
                return Result.retry()
            }

            when {
                response.isSuccessful -> {
                    val encryptedResponse = container.crypto.encryptOutbox(
                        response.body()?.toString() ?: "{}",
                    )
                    dao.markSynced(
                        operation.sequence,
                        encryptedResponse.iv,
                        encryptedResponse.value,
                    )
                    container.repository.markSyncSuccess()
                }
                response.code() == 401 -> {
                    dao.markAuthenticationRequired(operation.sequence)
                    return Result.success()
                }
                response.code() in 400..499 -> {
                    val code = response.errorBody()?.string()?.take(160) ?: "http_${response.code()}"
                    dao.markConflict(operation.sequence, code)
                    return Result.success()
                }
                else -> return Result.retry()
            }
        }
        return Result.success()
    }

    companion object {
        const val UNIQUE_NAME = "alramsha-driver-outbox-sync"
    }
}
