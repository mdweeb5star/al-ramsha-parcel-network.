export interface Identity {
  id: string;
  email: string;
  full_name: string;
  station_id: string | null;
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

export async function signIn(email: string, password: string): Promise<string> {
  const body = new URLSearchParams({ username: email, password });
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
  parcel: DeliveryRunParcel,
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
