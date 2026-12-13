export interface Identity {
  id: string;
  email: string;
  full_name: string;
  station_id: string | null;
  merchant_ids: string[];
  roles: string[];
  workspaces: string[];
}

export interface Station {
  id: string;
  code: string;
  name: string;
  zone_id: string;
  address_text: string | null;
  latitude: number | null;
  longitude: number | null;
  parcel_capacity: number | null;
  is_active: boolean;
}

export interface StationSchedule {
  id: string;
  station_id: string;
  service_type: string;
  weekday: number;
  starts_at: string;
  ends_at: string;
  effective_from: string | null;
  effective_to: string | null;
  is_active: boolean;
}

export interface DriverHome {
  user_id: string;
  full_name: string;
  email: string;
  station: Station | null;
  schedules: StationSchedule[];
  license_number: string | null;
  driver_status: string;
}

export interface DeliveryRun {
  id: string;
  code: string;
  station_id: string;
  driver_id: string;
  status: string;
  version: number;
  created_at: string;
  dispatched_at: string | null;
  completed_at: string | null;
}

export interface DeliveryRunParcel {
  parcel_id: string;
  tracking_number: string;
  status: string;
  parcel_version: number;
  attempts_used: number;
  attempts_remaining: number;
  recipient_name: string;
  recipient_phone: string | null;
  recipient_address: string | null;
  special_handling_notes: string | null;
  home_delivery_payer: "merchant" | "recipient" | null;
}

export interface DeliveryRunDetail extends DeliveryRun {
  parcels: DeliveryRunParcel[];
}

export interface DeliveryAttemptResult {
  parcel_id: string;
  attempt_number: number;
  attempt_status: string;
  parcel_status: string;
  parcel_version: number;
  home_delivery_fee_amount_dinars: string | null;
  home_delivery_fee_currency: string | null;
}

export interface DriverShift {
  id: string;
  driver_id: string;
  station_id: string;
  start_client_event_id: string;
  end_client_event_id: string | null;
  started_at: string;
  ended_at: string | null;
  version: number;
}

export interface DriverParcel {
  id: string;
  tracking_number: string;
  status: string;
  version: number;
  origin_station_id: string;
  destination_station_id: string;
}

export interface DriverParcelIntake {
  client_event_id: string;
  tracking_number?: string;
  destination_station_id: string;
  sender: { name: string; phone?: string; address_text?: string };
  recipient: { name: string; phone?: string; address_text?: string };
  special_handling_notes?: string;
  items: { description: string; quantity: number }[];
}

export interface DriverParcelIntakeResult {
  parcel: { id: string; tracking_number: string; status: string };
  label: { tracking_number: string; barcode_value: string; qr_payload: string; created_at: string };
}

export interface StationSession {
  id: string;
  code: string;
  station_id: string;
  schedule_id: string;
  collection_batch_id: string | null;
  service_date: string;
  kind: "collection" | "distribution";
  status: string;
  opened_at: string;
  closed_at: string | null;
}

export interface StationSessionScanResult {
  session_id: string;
  parcel_id: string;
  tracking_number: string;
  action: string;
  parcel_status: string;
  parcel_version: number;
}

export interface StationSessionEligibleParcelPage {
  items: { tracking_number: string; version: number }[];
  total: number;
  offset: number;
  limit: number;
}

const apiBase = (import.meta.env.VITE_API_BASE_URL || "/api/v1").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(public readonly status: number, message: string) {
    super(message);
    this.name = "ApiError";
  }
}

export async function apiRequest<T>(path: string, token: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${apiBase}${path}`, {
    ...init,
    headers: {
      Accept: "application/json",
      Authorization: `Bearer ${token}`,
      ...init?.headers,
    },
  });
  if (!response.ok) {
    let detail = `http_${response.status}`;
    try {
      const body = (await response.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      // Keep the status-based message when the server returns no JSON body.
    }
    throw new ApiError(response.status, detail);
  }
  return (await response.json()) as T;
}

export async function downloadCsv(path: string, token: string, filename: string): Promise<void> {
  const response = await fetch(`${apiBase}${path}`, {
    headers: { Accept: "text/csv", Authorization: `Bearer ${token}` },
  });
  if (!response.ok) {
    let detail = `http_${response.status}`;
    try {
      const body = (await response.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      // Keep the status-based message when the server returns no JSON body.
    }
    throw new ApiError(response.status, detail);
  }
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.hidden = true;
  document.body.append(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export async function publicApiRequest<T>(path: string): Promise<T> {
  const response = await fetch(`${apiBase}${path}`, { headers: { Accept: "application/json" } });
  if (!response.ok) {
    let detail = `http_${response.status}`;
    try {
      const body = (await response.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      // Keep the status-based message when the server returns no JSON body.
    }
    throw new Error(detail);
  }
  return (await response.json()) as T;
}

async function publicApiPost<T>(path: string, body: unknown): Promise<T> {
  const response = await fetch(`${apiBase}${path}`, {
    method: "POST",
    headers: { Accept: "application/json", "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    let detail = `http_${response.status}`;
    try {
      const result = (await response.json()) as { detail?: string };
      if (result.detail) detail = result.detail;
    } catch {
      // Keep the status-based message if the server returns no JSON body.
    }
    throw new Error(detail);
  }
  return (await response.json()) as T;
}

export function requestPasswordReset(identifier: string): Promise<{ message: string }> {
  return publicApiPost("/auth/password-reset/request", { identifier });
}

export function registerCustomerAccount(
  email: string,
  fullName: string,
  password: string,
): Promise<{ message: string }> {
  return publicApiPost("/auth/customer/register", {
    email,
    full_name: fullName,
    password,
  });
}

export function verifyCustomerAccount(token: string): Promise<{ message: string }> {
  return publicApiPost("/auth/customer/verify", { token });
}

export function resetPassword(token: string, newPassword: string): Promise<{ message: string }> {
  return publicApiPost("/auth/password-reset/confirm", { token, new_password: newPassword });
}

export function changePassword(token: string, currentPassword: string, newPassword: string): Promise<{ message: string }> {
  return apiRequest("/auth/password/change", token, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
  });
}

export async function signIn(identifier: string, password: string): Promise<string> {
  const body = new URLSearchParams({ username: identifier, password });
  const response = await fetch(`${apiBase}/auth/token`, {
    method: "POST",
    headers: { Accept: "application/json", "Content-Type": "application/x-www-form-urlencoded" },
    body,
  });
  if (!response.ok) {
    throw new Error(response.status === 401 ? "invalid_credentials" : `http_${response.status}`);
  }
  const result = (await response.json()) as { access_token: string };
  return result.access_token;
}

export function readIdentity(token: string): Promise<Identity> {
  return apiRequest<Identity>("/auth/me", token);
}

export function readDriverHome(token: string): Promise<DriverHome> {
  return apiRequest<DriverHome>("/drivers/me", token);
}

export function readDeliveryRuns(token: string): Promise<DeliveryRun[]> {
  return apiRequest<DeliveryRun[]>("/runs", token);
}

export function readDeliveryRun(token: string, runId: string): Promise<DeliveryRunDetail> {
  return apiRequest<DeliveryRunDetail>(`/runs/${encodeURIComponent(runId)}`, token);
}

export function submitDeliveryAttempt(
  token: string,
  runId: string,
  parcel: Pick<DeliveryRunParcel, "parcel_id" | "parcel_version">,
  values: { outcome: "delivered" | "failed"; proof_qr?: string; home_delivery_payment_method?: string; failure_reason?: "recipient_unavailable" | "other"; notes?: string },
  clientEventId: string,
): Promise<DeliveryAttemptResult> {
  return apiRequest<DeliveryAttemptResult>(`/runs/${encodeURIComponent(runId)}/parcels/${encodeURIComponent(parcel.parcel_id)}/attempt`, token, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      client_event_id: clientEventId,
      expected_parcel_version: parcel.parcel_version,
      ...values,
    }),
  });
}

export function readActiveDriverShift(token: string): Promise<DriverShift | null> {
  return apiRequest<DriverShift | null>("/drivers/me/shifts/active", token);
}

export function startDriverShift(token: string, clientEventId: string): Promise<DriverShift> {
  return apiRequest<DriverShift>("/drivers/me/shifts", token, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ client_event_id: clientEventId }),
  });
}

export function endDriverShift(token: string, shift: DriverShift, clientEventId: string): Promise<DriverShift> {
  return apiRequest<DriverShift>(`/drivers/me/shifts/${encodeURIComponent(shift.id)}/end`, token, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ client_event_id: clientEventId, expected_version: shift.version }),
  });
}

export function lookupDriverParcel(token: string, trackingNumber: string): Promise<DriverParcel> {
  return apiRequest<DriverParcel>(`/drivers/me/parcels/${encodeURIComponent(trackingNumber)}`, token);
}

export function listDriverIntakeStations(token: string): Promise<Station[]> {
  return apiRequest<Station[]>("/drivers/me/intake-stations", token);
}

export function registerDriverParcel(token: string, payload: DriverParcelIntake): Promise<DriverParcelIntakeResult> {
  return apiRequest<DriverParcelIntakeResult>("/drivers/me/parcels", token, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
  });
}

export function createStationSession(token: string, scheduleId: string, serviceDate: string): Promise<StationSession> {
  return apiRequest<StationSession>("/station-sessions", token, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ schedule_id: scheduleId, service_date: serviceDate }),
  });
}

export function readStationSession(token: string, sessionId: string): Promise<StationSession> {
  return apiRequest<StationSession>(`/station-sessions/${encodeURIComponent(sessionId)}`, token);
}

export function readStationSessionEligibleParcels(token: string, sessionId: string, offset: number): Promise<StationSessionEligibleParcelPage> {
  const query = new URLSearchParams({ offset: String(offset), limit: "100" });
  return apiRequest<StationSessionEligibleParcelPage>(`/station-sessions/${encodeURIComponent(sessionId)}/eligible-parcels?${query}`, token);
}

export function scanStationSessionParcel(token: string, sessionId: string, parcel: DriverParcel, clientEventId: string): Promise<StationSessionScanResult> {
  return apiRequest<StationSessionScanResult>(`/station-sessions/${encodeURIComponent(sessionId)}/scans`, token, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ tracking_number: parcel.tracking_number, expected_version: parcel.version, client_event_id: clientEventId }),
  });
}

export function submitStationSessionScan(
  token: string,
  sessionId: string,
  trackingNumber: string,
  expectedVersion: number,
  clientEventId: string,
): Promise<StationSessionScanResult> {
  return apiRequest<StationSessionScanResult>(`/station-sessions/${encodeURIComponent(sessionId)}/scans`, token, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ tracking_number: trackingNumber, expected_version: expectedVersion, client_event_id: clientEventId }),
  });
}

export function scanRecipientPickup(token: string, sessionId: string, parcel: DriverParcel, qrPayload: string, clientEventId: string): Promise<StationSessionScanResult> {
  return apiRequest<StationSessionScanResult>(`/station-sessions/${encodeURIComponent(sessionId)}/pickup-scans`, token, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ tracking_number: parcel.tracking_number, qr_payload: qrPayload, expected_version: parcel.version, client_event_id: clientEventId }),
  });
}

export function closeStationSession(token: string, sessionId: string): Promise<StationSession> {
  return apiRequest<StationSession>(`/station-sessions/${encodeURIComponent(sessionId)}/close`, token, { method: "POST" });
}
