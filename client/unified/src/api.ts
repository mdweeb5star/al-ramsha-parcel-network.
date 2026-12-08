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
