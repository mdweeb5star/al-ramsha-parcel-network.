package ly.alramsha.driver

import android.content.Context
import android.content.Intent
import android.content.res.Configuration
import android.graphics.Bitmap
import android.net.Uri
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Divider
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.google.mlkit.vision.barcode.common.Barcode
import com.google.mlkit.vision.codescanner.GmsBarcodeScanner
import com.google.mlkit.vision.codescanner.GmsBarcodeScanning
import com.google.mlkit.vision.codescanner.GmsBarcodeScannerOptions
import ly.alramsha.driver.data.remote.DeliveryRunDetail
import ly.alramsha.driver.data.remote.DeliveryRunParcel
import ly.alramsha.driver.data.remote.DriverParcelIntakePayload
import ly.alramsha.driver.data.remote.IntakeCustomer
import ly.alramsha.driver.data.remote.IntakeDimensions
import ly.alramsha.driver.data.remote.IntakeItem
import ly.alramsha.driver.data.remote.DriverParcelIntakeLabel
import ly.alramsha.driver.data.remote.StationSchedule
import ly.alramsha.driver.ui.DriverViewModel
import ly.alramsha.driver.ui.DriverUiState
import java.text.DateFormat
import java.util.Date
import java.util.Locale
import java.util.UUID
import com.google.zxing.BarcodeFormat
import com.google.zxing.qrcode.QRCodeWriter

private class IntakeItemDraft {
    var description by mutableStateOf("")
    var quantity by mutableStateOf("1")
}

class MainActivity : ComponentActivity() {
    override fun attachBaseContext(newBase: Context) {
        val language = newBase.getSharedPreferences("driver_preferences", MODE_PRIVATE)
            .getString("language", "en") ?: "en"
        val locale = Locale.forLanguageTag(language)
        Locale.setDefault(locale)
        val configuration = Configuration(newBase.resources.configuration).apply {
            setLocale(locale)
            setLayoutDirection(locale)
        }
        super.attachBaseContext(newBase.createConfigurationContext(configuration))
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            MaterialTheme {
                Surface(modifier = Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
                    DriverRoot()
                }
            }
        }
    }
}

@Composable
private fun DriverRoot(model: DriverViewModel = viewModel()) {
    val state by model.state.collectAsStateWithLifecycle()
    if (state.signedIn) DriverDashboard(state, model) else DriverLogin(state, model)
}

@Composable
private fun DriverLogin(state: DriverUiState, model: DriverViewModel) {
    var email by rememberSaveable { mutableStateOf("") }
    var password by rememberSaveable { mutableStateOf("") }
    var server by rememberSaveable { mutableStateOf(ly.alramsha.driver.BuildConfig.API_BASE_URL) }
    Column(
        modifier = Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(24.dp),
        verticalArrangement = Arrangement.Center,
    ) {
        Text(stringResource(R.string.app_name), style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.Bold)
        Spacer(Modifier.height(8.dp))
        Text(stringResource(R.string.login_title), style = MaterialTheme.typography.titleLarge)
        Spacer(Modifier.height(20.dp))
        OutlinedTextField(email, { email = it }, label = { Text(stringResource(R.string.email)) }, singleLine = true, modifier = Modifier.fillMaxWidth())
        Spacer(Modifier.height(8.dp))
        OutlinedTextField(
            password,
            { password = it },
            label = { Text(stringResource(R.string.password)) },
            visualTransformation = PasswordVisualTransformation(),
            singleLine = true,
            modifier = Modifier.fillMaxWidth(),
        )
        Spacer(Modifier.height(8.dp))
        OutlinedTextField(
            server,
            { server = it },
            label = { Text(stringResource(R.string.server_address)) },
            supportingText = { Text(stringResource(R.string.server_address_help)) },
            singleLine = true,
            modifier = Modifier.fillMaxWidth(),
        )
        Spacer(Modifier.height(12.dp))
        if (state.message != null) ErrorMessage(state.message)
        Button(
            onClick = {
                model.configureApi(normalizeBaseUrl(server))
                model.signIn(email, password)
            },
            enabled = !state.busy && email.isNotBlank() && password.isNotBlank() && validBaseUrl(server),
            modifier = Modifier.fillMaxWidth(),
        ) {
            if (state.busy) CircularProgressIndicator(strokeWidth = 2.dp) else Text(stringResource(R.string.sign_in))
        }
    }
}

@Composable
private fun DriverDashboard(state: DriverUiState, model: DriverViewModel) {
    val context = LocalContext.current
    Column(
        modifier = Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.SpaceBetween, modifier = Modifier.fillMaxWidth()) {
            Column(modifier = Modifier.weight(1f)) {
                Text(stringResource(R.string.app_name), style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
                Text(if (state.online) stringResource(R.string.online) else stringResource(R.string.offline))
            }
            LanguageButtons(onSelect = { setLanguage(context, it) })
            TextButton(onClick = model::signOut) { Text(stringResource(R.string.sign_out)) }
        }

        Card(modifier = Modifier.fillMaxWidth()) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Text(state.home?.fullName.orEmpty(), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                Text(stringResource(R.string.pending_sync, state.pendingCount))
                Text(stringResource(R.string.sync_conflicts, state.conflictCount))
                Text(stringResource(R.string.last_sync, formatSync(state.lastSyncMillis)))
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton(onClick = model::refresh, enabled = !state.busy) { Text(stringResource(R.string.refresh)) }
                }
            }
        }

        ShiftCard(state, model)
        StationCard(state, model)
        if (state.shift != null) ParcelIntakeCard(state, model)
        SessionCard(state, model)
        DeliveryRunsCard(state, model)
        if (state.message != null) ErrorMessage(state.message)
        if (state.busy) CircularProgressIndicator(modifier = Modifier.align(Alignment.CenterHorizontally))
    }
}

@Composable
private fun ParcelIntakeCard(state: DriverUiState, model: DriverViewModel) {
    val context = LocalContext.current
    var senderName by rememberSaveable { mutableStateOf("") }
    var senderPhone by rememberSaveable { mutableStateOf("") }
    var senderAddress by rememberSaveable { mutableStateOf("") }
    var recipientName by rememberSaveable { mutableStateOf("") }
    var recipientPhone by rememberSaveable { mutableStateOf("") }
    var recipientAddress by rememberSaveable { mutableStateOf("") }
    var destinationId by rememberSaveable { mutableStateOf("") }
    var destinationExpanded by remember { mutableStateOf(false) }
    var intakeEventId by rememberSaveable { mutableStateOf(UUID.randomUUID().toString()) }
    var trackingNumber by rememberSaveable { mutableStateOf("") }
    val intakeItems = remember { mutableStateListOf(IntakeItemDraft()) }
    var lengthMm by rememberSaveable { mutableStateOf("") }
    var widthMm by rememberSaveable { mutableStateOf("") }
    var heightMm by rememberSaveable { mutableStateOf("") }
    var weightG by rememberSaveable { mutableStateOf("") }
    var specialNotes by rememberSaveable { mutableStateOf("") }

    LaunchedEffect(state.intakeResult?.parcel?.id) {
        if (state.intakeResult != null) {
            senderName = ""
            senderPhone = ""
            senderAddress = ""
            recipientName = ""
            recipientPhone = ""
            recipientAddress = ""
            destinationId = ""
            trackingNumber = ""
            intakeItems.clear()
            intakeItems.add(IntakeItemDraft())
            lengthMm = ""
            widthMm = ""
            heightMm = ""
            weightG = ""
            specialNotes = ""
            intakeEventId = UUID.randomUUID().toString()
        }
    }

    val destination = state.intakeStations.firstOrNull { it.id == destinationId }
    val measurements = listOf(lengthMm, widthMm, heightMm, weightG)
    val measurementsValid = measurements.all { value ->
        value.isBlank() || (value.toIntOrNull()?.let { it > 0 } == true)
    }
    val itemsValid = intakeItems.isNotEmpty() && intakeItems.size <= 50 && intakeItems.all { item ->
        item.description.isNotBlank() && item.description.length <= 300 &&
            item.quantity.toIntOrNull()?.let { it in 1..10000 } == true
    }
    val valid = state.online && !state.busy && destination != null &&
        senderName.isNotBlank() && recipientName.isNotBlank() && itemsValid && measurementsValid

    Card(modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(stringResource(R.string.parcel_intake), style = MaterialTheme.typography.titleLarge)
            Text(stringResource(R.string.parcel_intake_online_only))
            Box {
                OutlinedButton(
                    onClick = { destinationExpanded = true },
                    enabled = state.intakeStations.isNotEmpty() && !state.busy,
                ) {
                    Text(destination?.let { "${it.name} (${it.code})" } ?: stringResource(R.string.choose_destination_station))
                }
                DropdownMenu(expanded = destinationExpanded, onDismissRequest = { destinationExpanded = false }) {
                    state.intakeStations.forEach { station ->
                        DropdownMenuItem(
                            text = { Text("${station.name} (${station.code})") },
                            onClick = { destinationId = station.id; destinationExpanded = false },
                        )
                    }
                }
            }
            if (state.intakeStations.isEmpty()) Text(stringResource(R.string.no_intake_stations))

            Text(stringResource(R.string.sender_details), style = MaterialTheme.typography.titleMedium)
            OutlinedTextField(senderName, { senderName = it }, label = { Text(stringResource(R.string.sender_name)) }, singleLine = true, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(senderPhone, { senderPhone = it }, label = { Text(stringResource(R.string.sender_phone)) }, singleLine = true, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(senderAddress, { senderAddress = it }, label = { Text(stringResource(R.string.sender_address)) }, modifier = Modifier.fillMaxWidth())

            Text(stringResource(R.string.recipient_details), style = MaterialTheme.typography.titleMedium)
            OutlinedTextField(recipientName, { recipientName = it }, label = { Text(stringResource(R.string.recipient_name)) }, singleLine = true, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(recipientPhone, { recipientPhone = it }, label = { Text(stringResource(R.string.recipient_phone)) }, singleLine = true, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(recipientAddress, { recipientAddress = it }, label = { Text(stringResource(R.string.recipient_address)) }, modifier = Modifier.fillMaxWidth())

            OutlinedTextField(trackingNumber, { trackingNumber = it }, label = { Text(stringResource(R.string.tracking_number_optional)) }, singleLine = true, modifier = Modifier.fillMaxWidth())
            OutlinedButton(onClick = { scanCode(context) { trackingNumber = it } }, enabled = !state.busy) {
                Text(stringResource(R.string.scan_tracking_label))
            }
            Text(stringResource(R.string.parcel_items), style = MaterialTheme.typography.titleMedium)
            intakeItems.forEachIndexed { index, item ->
                Text(stringResource(R.string.parcel_item_number, index + 1), fontWeight = FontWeight.SemiBold)
                OutlinedTextField(item.description, { item.description = it.take(300) }, label = { Text(stringResource(R.string.item_description)) }, singleLine = true, modifier = Modifier.fillMaxWidth())
                OutlinedTextField(item.quantity, { item.quantity = it.filter(Char::isDigit).take(5) }, label = { Text(stringResource(R.string.quantity)) }, singleLine = true, modifier = Modifier.fillMaxWidth())
                if (intakeItems.size > 1) {
                    TextButton(onClick = { intakeItems.removeAt(index) }, enabled = !state.busy) {
                        Text(stringResource(R.string.remove_item))
                    }
                }
            }
            OutlinedButton(onClick = { intakeItems.add(IntakeItemDraft()) }, enabled = !state.busy && intakeItems.size < 50) {
                Text(stringResource(R.string.add_item))
            }
            Text(stringResource(R.string.dimensions_metric), style = MaterialTheme.typography.titleMedium)
            OutlinedTextField(lengthMm, { lengthMm = it.filter(Char::isDigit).take(7) }, label = { Text(stringResource(R.string.length_mm)) }, singleLine = true, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(widthMm, { widthMm = it.filter(Char::isDigit).take(7) }, label = { Text(stringResource(R.string.width_mm)) }, singleLine = true, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(heightMm, { heightMm = it.filter(Char::isDigit).take(7) }, label = { Text(stringResource(R.string.height_mm)) }, singleLine = true, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(weightG, { weightG = it.filter(Char::isDigit).take(7) }, label = { Text(stringResource(R.string.weight_g)) }, singleLine = true, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(specialNotes, { specialNotes = it.take(1000) }, label = { Text(stringResource(R.string.special_handling_optional)) }, minLines = 2, modifier = Modifier.fillMaxWidth())

            state.intakeResult?.let { result ->
                Divider()
                GeneratedParcelLabel(result.label)
            }
            Button(
                onClick = {
                    val optionalInt: (String) -> Int? = { it.toIntOrNull() }
                    val dimensions = if (measurements.any(String::isNotBlank)) {
                        IntakeDimensions(optionalInt(lengthMm), optionalInt(widthMm), optionalInt(heightMm), optionalInt(weightG))
                    } else null
                    model.registerParcel(
                        DriverParcelIntakePayload(
                            clientEventId = intakeEventId,
                            trackingNumber = trackingNumber.trim().ifBlank { null },
                            destinationStationId = destination!!.id,
                            sender = IntakeCustomer(senderName.trim(), senderPhone.trim().ifBlank { null }, addressText = senderAddress.trim().ifBlank { null }),
                            recipient = IntakeCustomer(recipientName.trim(), recipientPhone.trim().ifBlank { null }, addressText = recipientAddress.trim().ifBlank { null }),
                            specialHandlingNotes = specialNotes.trim().ifBlank { null },
                            items = intakeItems.map { item -> IntakeItem(item.description.trim(), item.quantity.toInt()) },
                            dimensions = dimensions,
                        ),
                    )
                },
                enabled = valid,
                modifier = Modifier.fillMaxWidth(),
            ) {
                Text(stringResource(R.string.register_parcel))
            }
        }
    }
}

@Composable
private fun GeneratedParcelLabel(label: DriverParcelIntakeLabel) {
    val qrBitmap = remember(label.qrPayload) {
        runCatching {
            val matrix = QRCodeWriter().encode(label.qrPayload, BarcodeFormat.QR_CODE, 256, 256)
            Bitmap.createBitmap(256, 256, Bitmap.Config.ARGB_8888).apply {
                for (y in 0 until 256) {
                    for (x in 0 until 256) {
                        setPixel(x, y, if (matrix[x, y]) android.graphics.Color.BLACK else android.graphics.Color.WHITE)
                    }
                }
            }
        }.getOrNull()
    }
    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text(stringResource(R.string.parcel_created, label.trackingNumber), fontWeight = FontWeight.SemiBold)
        qrBitmap?.let {
            Image(
                bitmap = it.asImageBitmap(),
                contentDescription = stringResource(R.string.parcel_qr_label),
                modifier = Modifier.size(180.dp),
            )
        }
        Text(stringResource(R.string.barcode_value, label.barcodeValue))
        Text(stringResource(R.string.qr_payload_value, label.qrPayload))
    }
}

@Composable
private fun ShiftCard(state: DriverUiState, model: DriverViewModel) {
    Card(modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(stringResource(R.string.shift), style = MaterialTheme.typography.titleLarge)
            val shift = state.shift
            if (shift == null) {
                Text(stringResource(R.string.no_active_shift))
                Button(onClick = model::startShift, enabled = state.online && !state.busy) {
                    Text(stringResource(R.string.start_shift))
                }
            } else {
                Text(stringResource(R.string.shift_started, shift.startedAt))
                OutlinedButton(onClick = model::endShift, enabled = state.online && !state.busy) {
                    Text(stringResource(R.string.end_shift))
                }
            }
        }
    }
}

@Composable
private fun StationCard(state: DriverUiState, model: DriverViewModel) {
    val context = LocalContext.current
    val station = state.home?.station
    Card(modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(stringResource(R.string.station), style = MaterialTheme.typography.titleLarge)
            if (station == null) {
                Text(stringResource(R.string.no_assigned_station))
                return@Column
            }
            Text("${station.name} (${station.code})", fontWeight = FontWeight.SemiBold)
            station.addressText?.let { Text(it) }
            if (station.latitude != null && station.longitude != null) {
                OutlinedButton(onClick = {
                    val label = Uri.encode(station.name)
                    val uri = Uri.parse("geo:${station.latitude},${station.longitude}?q=${station.latitude},${station.longitude}($label)")
                    context.startActivity(Intent(Intent.ACTION_VIEW, uri))
                }) { Text(stringResource(R.string.navigate_to_station)) }
            }
            Text(stringResource(R.string.schedule), style = MaterialTheme.typography.titleMedium)
            val available = state.home.schedules.filter { it.isActive }
            if (available.isEmpty()) Text(stringResource(R.string.no_schedules))
            available.forEach { schedule -> ScheduleRow(schedule, state, model) }
        }
    }
}

@Composable
private fun ScheduleRow(schedule: StationSchedule, state: DriverUiState, model: DriverViewModel) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(modifier = Modifier.weight(1f)) {
            Text("${schedule.serviceType.replaceFirstChar { it.uppercase() }} · ${weekdayName(schedule.weekday)}")
            Text("${schedule.startsAt.take(5)}–${schedule.endsAt.take(5)}")
        }
        OutlinedButton(
            onClick = { model.startSession(schedule) },
            enabled = state.shift != null && state.activeSession == null && state.online && !state.busy,
        ) {
            Text(stringResource(if (schedule.serviceType == "collection") R.string.start_collection else R.string.start_distribution))
        }
    }
}

@Composable
private fun SessionCard(state: DriverUiState, model: DriverViewModel) {
    val context = LocalContext.current
    val session = state.activeSession ?: return
    var pickupTracking by rememberSaveable(session.id) { mutableStateOf("") }
    Card(modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(stringResource(R.string.active_session), style = MaterialTheme.typography.titleLarge)
            Text("${session.code} · ${session.kind} · ${session.serviceDate}", fontWeight = FontWeight.SemiBold)
            Button(onClick = {
                scanCode(context) { tracking -> model.scanSessionParcel(tracking) }
            }, enabled = !state.busy) {
                Text(stringResource(R.string.scan_session_parcel))
            }
            if (session.kind == "distribution") {
                OutlinedTextField(
                    value = pickupTracking,
                    onValueChange = { pickupTracking = it },
                    label = { Text(stringResource(R.string.tracking_number)) },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                OutlinedButton(
                    onClick = {
                        scanCode(context) { qr ->
                            if (pickupTracking.isNotBlank()) model.scanRecipientPickup(pickupTracking.trim(), qr)
                        }
                    },
                    enabled = pickupTracking.isNotBlank() && !state.busy,
                ) { Text(stringResource(R.string.scan_pickup_qr)) }
            }
            Text(stringResource(R.string.close_session_note))
            OutlinedButton(onClick = model::closeSession, enabled = !state.busy) {
                Text(stringResource(R.string.close_session))
            }
        }
    }
}

@Composable
private fun DeliveryRunsCard(state: DriverUiState, model: DriverViewModel) {
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(stringResource(R.string.assigned_runs), style = MaterialTheme.typography.titleLarge)
        if (state.runs.isEmpty()) Text(stringResource(R.string.no_runs))
        state.runs.forEach { run ->
            Card(modifier = Modifier.fillMaxWidth()) {
                Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text("${run.code} · ${run.status}", fontWeight = FontWeight.SemiBold)
                    Text(stringResource(R.string.run_created, run.createdAt))
                    OutlinedButton(onClick = { model.loadRun(run.id) }, enabled = !state.busy) {
                        Text(stringResource(R.string.open_run))
                    }
                    state.selectedRun?.takeIf { it.id == run.id }?.let { RunDetail(it, state, model) }
                }
            }
        }
    }
}

@Composable
private fun RunDetail(run: DeliveryRunDetail, state: DriverUiState, model: DriverViewModel) {
    val context = LocalContext.current
    Divider()
    Text(stringResource(R.string.run_parcels), style = MaterialTheme.typography.titleMedium)
    if (run.parcels.isEmpty()) Text(stringResource(R.string.no_run_parcels))
    run.parcels.forEach { parcel ->
        Column(verticalArrangement = Arrangement.spacedBy(4.dp), modifier = Modifier.padding(vertical = 8.dp)) {
            Text("${parcel.trackingNumber} · ${parcel.status}", fontWeight = FontWeight.SemiBold)
            Text(parcel.recipientName)
            Text(stringResource(R.string.delivery_attempts_used, parcel.attemptsUsed))
            parcel.recipientPhone?.let { Text(it) }
            parcel.recipientAddress?.let { Text(it) }
            parcel.specialHandlingNotes?.let { Text(stringResource(R.string.special_handling, it)) }
            if (parcel.status == "out_for_delivery" && run.status == "dispatched" && parcel.attemptsRemaining > 0) {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(onClick = {
                        scanCode(context, qrOnly = true) { qr -> model.markDelivered(run, parcel, qr) }
                    }, enabled = !state.busy) { Text(stringResource(R.string.mark_delivered)) }
                    FailedAttemptButton(parcel, run, model, state.busy)
                }
            }
            Divider()
        }
    }
}

@Composable
private fun FailedAttemptButton(
    parcel: DeliveryRunParcel,
    run: DeliveryRunDetail,
    model: DriverViewModel,
    disabled: Boolean,
) {
    var showDialog by remember(parcel.parcelId) { mutableStateOf(false) }
    OutlinedButton(onClick = { showDialog = true }, enabled = !disabled) {
        Text(stringResource(R.string.record_failed_attempt))
    }
    if (showDialog) {
        var reason by rememberSaveable(parcel.parcelId) { mutableStateOf("recipient_unavailable") }
        var notes by rememberSaveable(parcel.parcelId) { mutableStateOf("") }
        AlertDialog(
            onDismissRequest = { showDialog = false },
            title = { Text(stringResource(R.string.record_failed_attempt)) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        RadioButton(selected = reason == "recipient_unavailable", onClick = { reason = "recipient_unavailable" })
                        Text(stringResource(R.string.recipient_unavailable))
                    }
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        RadioButton(selected = reason == "other", onClick = { reason = "other" })
                        Text(stringResource(R.string.other_reason))
                    }
                    OutlinedTextField(
                        value = notes,
                        onValueChange = { if (it.length <= 1000) notes = it },
                        label = { Text(stringResource(R.string.failure_notes)) },
                        minLines = 2,
                        modifier = Modifier.fillMaxWidth(),
                    )
                }
            },
            confirmButton = {
                TextButton(onClick = {
                    model.markFailed(run, parcel, reason, notes)
                    showDialog = false
                }, enabled = notes.isNotBlank()) { Text(stringResource(R.string.save)) }
            },
            dismissButton = { TextButton(onClick = { showDialog = false }) { Text(stringResource(R.string.cancel)) } },
        )
    }
}

@Composable
private fun LanguageButtons(onSelect: (String) -> Unit) {
    Row {
        TextButton(onClick = { onSelect("en") }) { Text(stringResource(R.string.english)) }
        TextButton(onClick = { onSelect("ar") }) { Text(stringResource(R.string.arabic)) }
    }
}

@Composable
private fun ErrorMessage(message: String) {
    val displayed = when (message) {
        "saved_for_sync" -> stringResource(R.string.saved_offline)
        "failure_notes_required" -> stringResource(R.string.failure_notes_required)
        "start_your_shift_first" -> stringResource(R.string.start_your_shift_first)
        "no_active_station_session" -> stringResource(R.string.no_active_station_session)
        "operation_already_waiting_for_sync" -> stringResource(R.string.operation_waiting)
        "close_the_station_session_first" -> stringResource(R.string.close_session_first)
        "sync_pending_actions_before_ending_shift" -> stringResource(R.string.sync_before_end_shift)
        "distribution_session_required" -> stringResource(R.string.distribution_session_required)
        "login_required" -> stringResource(R.string.login_required)
        "parcel_intake_requires_connection" -> stringResource(R.string.parcel_intake_requires_connection)
        "active_driver_shift_required" -> stringResource(R.string.active_driver_shift_required)
        "destination_station_not_found" -> stringResource(R.string.destination_station_not_found)
        "parcel_intake_conflict" -> stringResource(R.string.parcel_intake_conflict)
        "tracking_number_conflict" -> stringResource(R.string.tracking_number_conflict)
        else -> message.takeIf { it.length <= 140 } ?: stringResource(R.string.error_generic)
    }
    Text(displayed, color = MaterialTheme.colorScheme.error)
}

private fun scanCode(context: Context, qrOnly: Boolean = false, onValue: (String) -> Unit) {
    val formats = if (qrOnly) {
        arrayOf(Barcode.FORMAT_QR_CODE)
    } else {
        arrayOf(
            Barcode.FORMAT_QR_CODE,
            Barcode.FORMAT_CODE_128,
            Barcode.FORMAT_CODE_39,
            Barcode.FORMAT_EAN_13,
            Barcode.FORMAT_UPC_A,
        )
    }
    val options = GmsBarcodeScannerOptions.Builder()
        .setBarcodeFormats(formats.first(), *formats.drop(1).toIntArray())
        .enableAutoZoom()
        .build()
    val scanner: GmsBarcodeScanner = GmsBarcodeScanning.getClient(context, options)
    scanner.startScan()
        .addOnSuccessListener { barcode -> barcode.rawValue?.let(onValue) }
}

private fun setLanguage(context: Context, language: String) {
    context.getSharedPreferences("driver_preferences", Context.MODE_PRIVATE)
        .edit().putString("language", language).apply()
    (context as? ComponentActivity)?.recreate()
}

private fun validBaseUrl(value: String): Boolean = runCatching {
    val uri = Uri.parse(normalizeBaseUrl(value))
    uri.scheme in setOf("http", "https") && !uri.host.isNullOrBlank()
}.getOrDefault(false)

private fun normalizeBaseUrl(value: String): String = if (value.endsWith('/')) value else "$value/"

private fun formatSync(millis: Long): String =
    if (millis <= 0L) "—" else DateFormat.getDateTimeInstance(DateFormat.SHORT, DateFormat.SHORT).format(Date(millis))

private fun weekdayName(weekday: Int): String {
    val day = java.time.DayOfWeek.of(if (weekday == 0) 7 else weekday)
    val locale = Locale.getDefault()
    return day.getDisplayName(java.time.format.TextStyle.FULL, locale)
}
