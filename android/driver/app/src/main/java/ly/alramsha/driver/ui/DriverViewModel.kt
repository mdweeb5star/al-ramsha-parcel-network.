package ly.alramsha.driver.ui

import android.app.Application
import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import ly.alramsha.driver.DriverApplication
import ly.alramsha.driver.data.CachedStationSession
import ly.alramsha.driver.data.DeliveryRunDetailParcel
import ly.alramsha.driver.data.remote.DeliveryRun
import ly.alramsha.driver.data.remote.DeliveryRunDetail
import ly.alramsha.driver.data.remote.DriverHome
import ly.alramsha.driver.data.remote.DriverParcelIntakePayload
import ly.alramsha.driver.data.remote.DriverParcelIntakeResult
import ly.alramsha.driver.data.remote.DriverShift
import ly.alramsha.driver.data.remote.MobileStation
import ly.alramsha.driver.data.remote.StationSchedule
import ly.alramsha.driver.data.remote.StationSession
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.launch
import java.time.LocalDate

data class DriverUiState(
    val busy: Boolean = false,
    val signedIn: Boolean = false,
    val email: String = "",
    val home: DriverHome? = null,
    val intakeStations: List<MobileStation> = emptyList(),
    val intakeResult: DriverParcelIntakeResult? = null,
    val shift: DriverShift? = null,
    val runs: List<DeliveryRun> = emptyList(),
    val selectedRun: DeliveryRunDetail? = null,
    val activeSession: CachedStationSession? = null,
    val pendingCount: Int = 0,
    val conflictCount: Int = 0,
    val lastSyncMillis: Long = 0L,
    val online: Boolean = false,
    val message: String? = null,
)

class DriverViewModel(application: Application) : AndroidViewModel(application) {
    private val container = (application as DriverApplication).container
    private val repository = container.repository
    private val _state = MutableStateFlow(
        DriverUiState(signedIn = repository.hasSession(), online = hasInternet(application)),
    )
    val state: StateFlow<DriverUiState> = _state.asStateFlow()

    init {
        viewModelScope.launch {
            repository.pendingCount.collectLatest { count -> _state.value = _state.value.copy(pendingCount = count) }
        }
        viewModelScope.launch {
            repository.conflictCount.collectLatest { count -> _state.value = _state.value.copy(conflictCount = count) }
        }
        if (_state.value.signedIn) refresh()
    }

    fun signIn(email: String, password: String) = runAction {
        val home = repository.signIn(email, password)
        _state.value = _state.value.copy(
            signedIn = true,
            email = email,
            home = home,
            message = null,
        )
        refreshOperationalData()
    }

    fun configureApi(baseUrl: String) = container.configureApi(baseUrl)

    fun signOut() {
        repository.signOut()
        _state.value = DriverUiState(online = hasInternet(getApplication()))
    }

    fun refresh() = runAction { refreshOperationalData() }

    fun loadRun(runId: String) = runAction {
        val detail = repository.loadRun(runId)
        _state.value = _state.value.copy(selectedRun = detail, message = null)
    }

    fun startShift() = runAction {
        val shift = repository.startShift()
        val stations = runCatching { repository.loadIntakeStations() }.getOrDefault(emptyList())
        _state.value = _state.value.copy(shift = shift, intakeStations = stations, message = null)
    }

    fun endShift() = runAction {
        val current = _state.value.shift ?: error("no_active_shift")
        if (_state.value.activeSession?.let { it.kind.isNotBlank() } == true) {
            error("close_the_station_session_first")
        }
        if (_state.value.pendingCount > 0) error("sync_pending_actions_before_ending_shift")
        repository.endShift(current)
        _state.value = _state.value.copy(shift = null, intakeStations = emptyList(), message = null)
    }

    fun registerParcel(payload: DriverParcelIntakePayload) = runAction {
        if (_state.value.shift == null) error("start_your_shift_first")
        if (!_state.value.online) error("parcel_intake_requires_connection")
        val result = repository.registerDriverParcel(payload)
        _state.value = _state.value.copy(intakeResult = result, message = null)
    }

    fun startSession(schedule: StationSchedule) = runAction {
        if (_state.value.shift == null) error("start_your_shift_first")
        val session = repository.createSession(schedule.id, LocalDate.now().toString())
        _state.value = _state.value.copy(
            activeSession = CachedStationSession(
                id = session.id,
                code = session.code,
                kind = session.kind,
                serviceDate = session.serviceDate,
                scheduleId = session.scheduleId,
            ),
            message = null,
        )
    }

    fun scanSessionParcel(trackingNumber: String) = runAction {
        val session = _state.value.activeSession ?: error("no_active_station_session")
        if (_state.value.shift == null) error("start_your_shift_first")
        val parcel = repository.lookupParcel(trackingNumber)
        repository.queueSessionScan(session.id, parcel)
        _state.value = _state.value.copy(message = "saved_for_sync")
    }

    fun scanRecipientPickup(trackingNumber: String, qrPayload: String) = runAction {
        val session = _state.value.activeSession ?: error("no_active_station_session")
        if (session.kind != "distribution") error("distribution_session_required")
        val parcel = repository.lookupParcel(trackingNumber)
        repository.queueRecipientPickup(session.id, parcel, qrPayload)
        _state.value = _state.value.copy(message = "saved_for_sync")
    }

    fun closeSession() = runAction {
        val session = _state.value.activeSession ?: error("no_active_station_session")
        repository.closeSession(session.id)
        _state.value = _state.value.copy(activeSession = null, message = "saved_for_sync")
    }

    fun markDelivered(run: DeliveryRunDetail, parcel: ly.alramsha.driver.data.remote.DeliveryRunParcel, qr: String) = runAction {
        repository.queueDeliveryAttempt(
            runId = run.id,
            parcel = DeliveryRunDetailParcel(parcel.parcelId, parcel.trackingNumber, parcel.parcelVersion),
            outcome = "delivered",
            qrProof = qr,
        )
        _state.value = _state.value.copy(message = "saved_for_sync")
    }

    fun markFailed(
        run: DeliveryRunDetail,
        parcel: ly.alramsha.driver.data.remote.DeliveryRunParcel,
        reason: String,
        notes: String,
    ) = runAction {
        if (notes.isBlank()) error("failure_notes_required")
        repository.queueDeliveryAttempt(
            runId = run.id,
            parcel = DeliveryRunDetailParcel(parcel.parcelId, parcel.trackingNumber, parcel.parcelVersion),
            outcome = "failed",
            failureReason = reason,
            notes = notes.trim(),
        )
        _state.value = _state.value.copy(message = "saved_for_sync")
    }

    fun clearMessage() {
        _state.value = _state.value.copy(message = null)
    }

    private suspend fun refreshOperationalData() {
        val home = repository.loadHome()
        val runs = repository.loadRuns()
        val activeShift = runCatching { repository.readActiveShift() }.getOrNull()
        val intakeStations = if (activeShift != null) {
            runCatching { repository.loadIntakeStations() }.getOrDefault(emptyList())
        } else {
            emptyList()
        }
        val session = repository.currentSession()
        val currentSession = if (session != null && _state.value.online) {
            runCatching { repository.refreshSession(session.id) }
                .getOrNull()
                ?.takeIf { it.status == "open" }
                ?.let {
                    CachedStationSession(it.id, it.code, it.kind, it.serviceDate, it.scheduleId)
                }
        } else {
            session
        }
        _state.value = _state.value.copy(
            signedIn = true,
            home = home,
            intakeStations = intakeStations,
            runs = runs,
            shift = activeShift,
            activeSession = currentSession,
            lastSyncMillis = repository.lastSyncMillis(),
            online = hasInternet(getApplication()),
            message = null,
        )
    }

    private fun runAction(block: suspend () -> Unit) {
        viewModelScope.launch {
            _state.value = _state.value.copy(busy = true, online = hasInternet(getApplication()))
            try {
                block()
            } catch (error: Exception) {
                _state.value = _state.value.copy(message = error.message ?: "request_failed")
            } finally {
                _state.value = _state.value.copy(busy = false, online = hasInternet(getApplication()))
            }
        }
    }

    private fun hasInternet(context: Context): Boolean {
        val manager = context.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        val network = manager.activeNetwork ?: return false
        val capabilities = manager.getNetworkCapabilities(network) ?: return false
        return capabilities.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
    }
}
