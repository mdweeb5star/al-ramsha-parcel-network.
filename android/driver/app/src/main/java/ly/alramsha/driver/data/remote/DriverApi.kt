package ly.alramsha.driver.data.remote

import com.google.gson.JsonObject
import com.google.gson.annotations.SerializedName
import retrofit2.Response
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory
import retrofit2.http.Body
import retrofit2.http.Field
import retrofit2.http.FormUrlEncoded
import retrofit2.http.GET
import retrofit2.http.HeaderMap
import retrofit2.http.POST
import retrofit2.http.Path
import retrofit2.http.Url
import okhttp3.OkHttpClient
import java.util.concurrent.TimeUnit

data class AccessToken(
    @SerializedName("access_token") val accessToken: String,
    @SerializedName("token_type") val tokenType: String = "bearer",
)

data class DriverIdentity(
    val id: String,
    val email: String,
    @SerializedName("full_name") val fullName: String,
    @SerializedName("station_id") val stationId: String?,
    val roles: List<String> = emptyList(),
)

data class MobileStation(
    val id: String,
    val code: String,
    val name: String,
    @SerializedName("address_text") val addressText: String?,
    val latitude: Double?,
    val longitude: Double?,
)

data class StationSchedule(
    val id: String,
    @SerializedName("station_id") val stationId: String,
    @SerializedName("service_type") val serviceType: String,
    val weekday: Int,
    @SerializedName("starts_at") val startsAt: String,
    @SerializedName("ends_at") val endsAt: String,
    @SerializedName("effective_from") val effectiveFrom: String?,
    @SerializedName("effective_to") val effectiveTo: String?,
    @SerializedName("is_active") val isActive: Boolean,
)

data class DriverHome(
    @SerializedName("user_id") val userId: String,
    @SerializedName("full_name") val fullName: String,
    val email: String,
    val station: MobileStation?,
    val schedules: List<StationSchedule> = emptyList(),
    @SerializedName("license_number") val licenseNumber: String?,
    @SerializedName("driver_status") val driverStatus: String,
)

data class DriverShift(
    val id: String,
    @SerializedName("driver_id") val driverId: String,
    @SerializedName("station_id") val stationId: String,
    @SerializedName("start_client_event_id") val startClientEventId: String,
    @SerializedName("end_client_event_id") val endClientEventId: String?,
    @SerializedName("started_at") val startedAt: String,
    @SerializedName("ended_at") val endedAt: String?,
    val version: Int,
)

data class DeliveryRun(
    val id: String,
    val code: String,
    @SerializedName("station_id") val stationId: String,
    @SerializedName("driver_id") val driverId: String,
    val status: String,
    val version: Int,
    @SerializedName("created_at") val createdAt: String,
)

data class DeliveryRunParcel(
    @SerializedName("parcel_id") val parcelId: String,
    @SerializedName("tracking_number") val trackingNumber: String,
    val status: String,
    @SerializedName("parcel_version") val parcelVersion: Int,
    @SerializedName("attempts_used") val attemptsUsed: Int,
    @SerializedName("attempts_remaining") val attemptsRemaining: Int,
    @SerializedName("recipient_name") val recipientName: String,
    @SerializedName("recipient_phone") val recipientPhone: String?,
    @SerializedName("recipient_address") val recipientAddress: String?,
    @SerializedName("special_handling_notes") val specialHandlingNotes: String?,
)

data class DeliveryRunDetail(
    val id: String,
    val code: String,
    @SerializedName("station_id") val stationId: String,
    @SerializedName("driver_id") val driverId: String,
    val status: String,
    val version: Int,
    val parcels: List<DeliveryRunParcel>,
)

data class DriverParcel(
    val id: String,
    @SerializedName("tracking_number") val trackingNumber: String,
    val status: String,
    val version: Int,
    @SerializedName("origin_station_id") val originStationId: String,
    @SerializedName("destination_station_id") val destinationStationId: String,
)

data class IntakeCustomer(
    val name: String,
    val phone: String? = null,
    val email: String? = null,
    @SerializedName("address_text") val addressText: String? = null,
)

data class IntakeItem(
    val description: String,
    val quantity: Int = 1,
)

data class IntakeDimensions(
    @SerializedName("length_mm") val lengthMm: Int? = null,
    @SerializedName("width_mm") val widthMm: Int? = null,
    @SerializedName("height_mm") val heightMm: Int? = null,
    @SerializedName("weight_g") val weightG: Int? = null,
)

data class DriverParcelIntakePayload(
    @SerializedName("client_event_id") val clientEventId: String,
    @SerializedName("tracking_number") val trackingNumber: String? = null,
    @SerializedName("destination_station_id") val destinationStationId: String,
    val sender: IntakeCustomer,
    val recipient: IntakeCustomer,
    @SerializedName("special_handling_notes") val specialHandlingNotes: String? = null,
    val items: List<IntakeItem> = emptyList(),
    val dimensions: IntakeDimensions? = null,
)

data class DriverParcelIntakeLabel(
    @SerializedName("tracking_number") val trackingNumber: String,
    @SerializedName("barcode_value") val barcodeValue: String,
    @SerializedName("qr_payload") val qrPayload: String,
    @SerializedName("created_at") val createdAt: String,
)

data class DriverParcelIntakeRecord(
    val id: String,
    @SerializedName("tracking_number") val trackingNumber: String,
    val status: String,
    val version: Int,
)

data class DriverParcelIntakeResult(
    val parcel: DriverParcelIntakeRecord,
    val label: DriverParcelIntakeLabel,
)

data class StationSession(
    val id: String,
    val code: String,
    @SerializedName("station_id") val stationId: String,
    @SerializedName("schedule_id") val scheduleId: String,
    @SerializedName("collection_batch_id") val collectionBatchId: String?,
    @SerializedName("service_date") val serviceDate: String,
    val kind: String,
    val status: String,
    @SerializedName("opened_at") val openedAt: String,
    @SerializedName("closed_at") val closedAt: String?,
)

data class ScanResult(
    @SerializedName("session_id") val sessionId: String,
    @SerializedName("parcel_id") val parcelId: String,
    @SerializedName("tracking_number") val trackingNumber: String,
    val action: String,
    @SerializedName("parcel_status") val parcelStatus: String,
    @SerializedName("parcel_version") val parcelVersion: Int,
)

interface DriverApi {
    @FormUrlEncoded
    @POST("auth/token")
    suspend fun login(
        @Field("username") email: String,
        @Field("password") password: String,
    ): AccessToken

    @GET("auth/me")
    suspend fun me(@retrofit2.http.Header("Authorization") authorization: String): DriverIdentity

    @GET("drivers/me")
    suspend fun driverHome(@retrofit2.http.Header("Authorization") authorization: String): DriverHome

    @GET("drivers/me/shifts/active")
    suspend fun activeShift(@retrofit2.http.Header("Authorization") authorization: String): DriverShift?

    @POST("drivers/me/shifts")
    suspend fun startShift(
        @retrofit2.http.Header("Authorization") authorization: String,
        @Body payload: JsonObject,
    ): DriverShift

    @POST("drivers/me/shifts/{shiftId}/end")
    suspend fun endShift(
        @retrofit2.http.Header("Authorization") authorization: String,
        @Path("shiftId") shiftId: String,
        @Body payload: JsonObject,
    ): DriverShift

    @GET("drivers/me/parcels/{trackingNumber}")
    suspend fun parcelByTracking(
        @retrofit2.http.Header("Authorization") authorization: String,
        @Path("trackingNumber") trackingNumber: String,
    ): DriverParcel

    @GET("drivers/me/intake-stations")
    suspend fun intakeStations(
        @retrofit2.http.Header("Authorization") authorization: String,
    ): List<MobileStation>

    @POST("drivers/me/parcels")
    suspend fun registerDriverParcel(
        @retrofit2.http.Header("Authorization") authorization: String,
        @Body payload: DriverParcelIntakePayload,
    ): DriverParcelIntakeResult

    @GET("runs")
    suspend fun runs(@retrofit2.http.Header("Authorization") authorization: String): List<DeliveryRun>

    @GET("runs/{runId}")
    suspend fun run(
        @retrofit2.http.Header("Authorization") authorization: String,
        @Path("runId") runId: String,
    ): DeliveryRunDetail

    @POST("station-sessions")
    suspend fun createStationSession(
        @retrofit2.http.Header("Authorization") authorization: String,
        @Body payload: JsonObject,
    ): StationSession

    @GET("station-sessions/{sessionId}")
    suspend fun stationSession(
        @retrofit2.http.Header("Authorization") authorization: String,
        @Path("sessionId") sessionId: String,
    ): StationSession

    @POST("station-sessions/{sessionId}/scans")
    suspend fun scanSessionParcel(
        @retrofit2.http.Header("Authorization") authorization: String,
        @Path("sessionId") sessionId: String,
        @Body payload: JsonObject,
    ): ScanResult

    @POST("station-sessions/{sessionId}/pickup-scans")
    suspend fun scanCustomerPickup(
        @retrofit2.http.Header("Authorization") authorization: String,
        @Path("sessionId") sessionId: String,
        @Body payload: JsonObject,
    ): ScanResult

    @POST("station-sessions/{sessionId}/close")
    suspend fun closeStationSession(
        @retrofit2.http.Header("Authorization") authorization: String,
        @Path("sessionId") sessionId: String,
    ): StationSession

    @POST
    suspend fun syncOperation(
        @Url path: String,
        @HeaderMap headers: Map<String, String>,
        @Body payload: JsonObject,
    ): Response<JsonObject>
}

object DriverApiFactory {
    fun create(baseUrl: String): DriverApi {
        val normalizedUrl = if (baseUrl.endsWith('/')) baseUrl else "$baseUrl/"
        val client = OkHttpClient.Builder()
            .connectTimeout(15, TimeUnit.SECONDS)
            .readTimeout(30, TimeUnit.SECONDS)
            .writeTimeout(30, TimeUnit.SECONDS)
            .build()
        return Retrofit.Builder()
            .baseUrl(normalizedUrl)
            .client(client)
            .addConverterFactory(GsonConverterFactory.create())
            .build()
            .create(DriverApi::class.java)
    }
}
