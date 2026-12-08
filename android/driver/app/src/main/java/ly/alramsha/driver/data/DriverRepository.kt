package ly.alramsha.driver.data

import android.content.Context
import com.google.gson.Gson
import com.google.gson.JsonObject
import com.google.gson.reflect.TypeToken
import androidx.work.Constraints
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.workDataOf
import androidx.work.BackoffPolicy
import ly.alramsha.driver.BuildConfig
import ly.alramsha.driver.data.local.CachedSnapshot
import ly.alramsha.driver.data.local.DeviceCrypto
import ly.alramsha.driver.data.local.DriverDatabase
import ly.alramsha.driver.data.local.PendingOperation
import ly.alramsha.driver.data.remote.AccessToken
import ly.alramsha.driver.data.remote.DeliveryRun
import ly.alramsha.driver.data.remote.DeliveryRunDetail
import ly.alramsha.driver.data.remote.DriverApi
import ly.alramsha.driver.data.remote.DriverApiFactory
import ly.alramsha.driver.data.remote.DriverHome
import ly.alramsha.driver.data.remote.DriverParcelIntakePayload
import ly.alramsha.driver.data.remote.DriverParcelIntakeResult
import ly.alramsha.driver.data.remote.DriverParcel
import ly.alramsha.driver.data.remote.DriverShift
import ly.alramsha.driver.data.remote.ScanResult
import ly.alramsha.driver.data.remote.StationSession
import ly.alramsha.driver.sync.OutboxSyncWorker
import kotlinx.coroutines.flow.Flow
import retrofit2.HttpException
import java.io.IOException
import java.time.Instant
import java.util.UUID

data class CachedStationSession(
    val id: String,
    val code: String,
    val kind: String,
    val serviceDate: String,
    val scheduleId: String,
)

class DriverRepository(
    context: Context,
    api: DriverApi,
    private val database: DriverDatabase,
    private val crypto: DeviceCrypto,
) {
    @Volatile
    private var api: DriverApi = api
    private val appContext = context.applicationContext
    private val preferences = appContext.getSharedPreferences("driver_preferences", Context.MODE_PRIVATE)
    private val dao = database.offlineDao()
    private val gson = Gson()

    val pendingCount: Flow<Int> = dao.observePendingCount()
    val conflictCount: Flow<Int> = dao.observeConflictCount()
    val recentOperations: Flow<List<PendingOperation>> = dao.observeRecent()

    fun hasSession(): Boolean = crypto.readToken() != null

    fun configureApi(baseUrl: String) {
        api = DriverApiFactory.create(baseUrl)
    }

    fun signOut() {
        crypto.clearToken()
    }

    fun lastSyncMillis(): Long = preferences.getLong("last_successful_sync", 0L)

    suspend fun signIn(email: String, password: String): DriverHome {
        val token: AccessToken = api.login(email.trim().lowercase(), password)
        crypto.encryptToken(token.accessToken)
        dao.resumeAfterLogin()
        val home = api.driverHome(authorization())
        cache("driver_home", home)
        loadRuns()
        return home
    }

    suspend fun loadHome(): DriverHome = onlineOrCached("driver_home") {
        api.driverHome(authorization())
    }

    suspend fun loadRuns(): List<DeliveryRun> = onlineOrCached("assigned_runs") {
        api.runs(authorization())
    }

    suspend fun loadRun(runId: String): DeliveryRunDetail = onlineOrCached("run:$runId") {
        api.run(authorization(), runId)
    }

    suspend fun readActiveShift(): DriverShift? = api.activeShift(authorization())

    suspend fun startShift(): DriverShift {
        val body = JsonObject().apply { addProperty("client_event_id", UUID.randomUUID().toString()) }
        return api.startShift(authorization(), body)
    }

    suspend fun endShift(shift: DriverShift): DriverShift {
        val body = JsonObject().apply {
            addProperty("client_event_id", UUID.randomUUID().toString())
            addProperty("expected_version", shift.version)
        }
        return api.endShift(authorization(), shift.id, body)
    }

    suspend fun createSession(scheduleId: String, serviceDate: String): StationSession {
        val body = JsonObject().apply {
            addProperty("schedule_id", scheduleId)
            addProperty("service_date", serviceDate)
        }
        val session = api.createStationSession(authorization(), body)
        saveCurrentSession(session)
        return session
    }

    suspend fun currentSession(): CachedStationSession? = readCached("active_station_session")

    suspend fun refreshSession(sessionId: String): StationSession {
        val session = api.stationSession(authorization(), sessionId)
        if (session.status == "closed") clearCurrentSession() else saveCurrentSession(session)
        return session
    }

    suspend fun closeSession(sessionId: String) {
        enqueue(
            apiPath = "station-sessions/$sessionId/close",
            payload = JsonObject(),
            aggregateId = "session:$sessionId",
        )
        clearCurrentSession()
    }

    suspend fun lookupParcel(trackingNumber: String): DriverParcel = onlineOrCached("parcel:$trackingNumber") {
        api.parcelByTracking(authorization(), trackingNumber.trim())
    }

    suspend fun loadIntakeStations() = api.intakeStations(authorization())

    suspend fun registerDriverParcel(payload: DriverParcelIntakePayload): DriverParcelIntakeResult =
        api.registerDriverParcel(authorization(), payload)

    suspend fun queueSessionScan(sessionId: String, parcel: DriverParcel) {
        val eventId = UUID.randomUUID().toString()
        val body = JsonObject().apply {
            addProperty("tracking_number", parcel.trackingNumber)
            addProperty("client_event_id", eventId)
            addProperty("expected_version", parcel.version)
        }
        enqueue("station-sessions/$sessionId/scans", body, "parcel:${parcel.id}", eventId)
    }

    suspend fun queueRecipientPickup(sessionId: String, parcel: DriverParcel, qrPayload: String) {
        val eventId = UUID.randomUUID().toString()
        val body = JsonObject().apply {
            addProperty("tracking_number", parcel.trackingNumber)
            addProperty("qr_payload", qrPayload)
            addProperty("client_event_id", eventId)
            addProperty("expected_version", parcel.version)
        }
        enqueue("station-sessions/$sessionId/pickup-scans", body, "parcel:${parcel.id}", eventId)
    }

    suspend fun queueDeliveryAttempt(
        runId: String,
        parcel: DeliveryRunDetailParcel,
        outcome: String,
        qrProof: String? = null,
        failureReason: String? = null,
        notes: String? = null,
    ) {
        val eventId = UUID.randomUUID().toString()
        val body = JsonObject().apply {
            addProperty("client_event_id", eventId)
            addProperty("expected_parcel_version", parcel.parcelVersion)
            addProperty("outcome", outcome)
            if (qrProof != null) addProperty("proof_qr", qrProof)
            if (failureReason != null) addProperty("failure_reason", failureReason)
            if (notes != null) addProperty("notes", notes)
        }
        enqueue(
            "runs/$runId/parcels/${parcel.parcelId}/attempt",
            body,
            "parcel:${parcel.parcelId}",
            eventId,
        )
    }

    suspend fun submitOfflineOperation(path: String, payload: JsonObject, aggregateId: String?) {
        enqueue(path, payload, aggregateId)
    }

    suspend fun enqueue(
        apiPath: String,
        payload: JsonObject,
        aggregateId: String?,
        eventId: String = payload.get("client_event_id")?.asString ?: UUID.randomUUID().toString(),
    ) {
        if (aggregateId != null && dao.activeOperationsFor(aggregateId) > 0) {
            throw IllegalStateException("operation_already_waiting_for_sync")
        }
        if (!payload.has("client_event_id") && apiPath.substringAfterLast('/') != "close") {
            payload.addProperty("client_event_id", eventId)
        }
        val encrypted = crypto.encryptOutbox(gson.toJson(payload))
        dao.enqueue(
            PendingOperation(
                eventId = eventId,
                userId = currentUserId(),
                deviceId = crypto.deviceId,
                clientTime = Instant.now().toString(),
                apiPath = apiPath,
                aggregateId = aggregateId,
                payloadIv = encrypted.iv,
                payloadCipherText = encrypted.value,
            ),
        )
        scheduleSync()
    }

    fun markSyncSuccess() {
        preferences.edit().putLong("last_successful_sync", System.currentTimeMillis()).apply()
    }

    private suspend fun currentUserId(): String {
        val cached: DriverHome? = readCached("driver_home")
        return cached?.userId ?: api.me(authorization()).id
    }

    private fun authorization(): String = "Bearer ${crypto.readToken() ?: throw IllegalStateException("login_required")}"

    private suspend inline fun <reified T : Any> onlineOrCached(
        key: String,
        crossinline load: suspend () -> T,
    ): T {
        try {
            val value = load()
            cache(key, value)
            return value
        } catch (error: Exception) {
            if (error is HttpException && error.code() < 500) throw error
            if (error !is IOException && error !is HttpException) throw error
            return readCached<T>(key) ?: throw error
        }
    }

    private suspend fun <T> cache(key: String, value: T) {
        val encrypted = crypto.encryptOutbox(gson.toJson(value))
        dao.saveSnapshot(
            CachedSnapshot(
                cacheKey = key,
                payloadIv = encrypted.iv,
                payloadCipherText = encrypted.value,
                savedAtEpochMillis = System.currentTimeMillis(),
            ),
        )
    }

    private suspend inline fun <reified T> readCached(key: String): T? {
        val cached = dao.snapshot(key) ?: return null
        return runCatching {
            val clearText = crypto.decryptOutbox(
                ly.alramsha.driver.data.local.CipherText(cached.payloadIv, cached.payloadCipherText),
            )
            gson.fromJson<T>(clearText, object : TypeToken<T>() {}.type)
        }.getOrNull()
    }

    private suspend fun saveCurrentSession(session: StationSession) {
        cache(
            "active_station_session",
            CachedStationSession(
                id = session.id,
                code = session.code,
                kind = session.kind,
                serviceDate = session.serviceDate,
                scheduleId = session.scheduleId,
            ),
        )
    }

    private suspend fun clearCurrentSession() {
        dao.deleteSnapshot("active_station_session")
    }

    private fun scheduleSync() {
        val constraints = Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build()
        val request = OneTimeWorkRequestBuilder<OutboxSyncWorker>()
            .setConstraints(constraints)
            .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 30, java.util.concurrent.TimeUnit.SECONDS)
            .build()
        WorkManager.getInstance(appContext).enqueueUniqueWork(
            OutboxSyncWorker.UNIQUE_NAME,
            ExistingWorkPolicy.APPEND_OR_REPLACE,
            request,
        )
    }
}

data class DeliveryRunDetailParcel(
    val parcelId: String,
    val trackingNumber: String,
    val parcelVersion: Int,
)

class AppContainer(context: Context) {
    private val appContext = context.applicationContext
    val crypto = DeviceCrypto(context.applicationContext)
    val database = DriverDatabase.create(context.applicationContext)
    private val preferences = appContext.getSharedPreferences("driver_preferences", Context.MODE_PRIVATE)
    val api = DriverApiFactory.create(preferences.getString("api_base_url", BuildConfig.API_BASE_URL) ?: BuildConfig.API_BASE_URL)
    val repository = DriverRepository(context.applicationContext, api, database, crypto)

    fun configureApi(baseUrl: String) {
        preferences.edit().putString("api_base_url", baseUrl).apply()
        repository.configureApi(baseUrl)
    }
}
