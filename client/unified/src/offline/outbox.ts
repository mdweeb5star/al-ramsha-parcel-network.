export type WarehouseScanPath =
  | "/warehouse/local-receipts"
  | "/warehouse/sort-scans"
  | `/warehouse/manifests/${string}/receipts`;

export type WarehouseScanPayload = {
  tracking_number: string;
  client_event_id: string;
  expected_version?: number;
  lane?: string | null;
  expected_manifest_version?: number;
  expected_parcel_version?: number;
  condition?: "normal" | "damaged";
};

export type OutboxAction = {
  id: string;
  user_id: string;
  station_id: string | null;
  path: WarehouseScanPath;
  payload: WarehouseScanPayload;
  created_at: string;
  attempts: number;
  state: "pending" | "failed";
  last_error: string | null;
};

export type DriverAttemptValues = {
  outcome: "failed";
  failure_reason: "recipient_unavailable" | "other";
  notes: string;
};

export type DriverAttemptAction = {
  id: string;
  user_id: string;
  run_id: string;
  parcel_id: string;
  expected_parcel_version: number;
  values: DriverAttemptValues;
  created_at: string;
  attempts: number;
  state: "pending" | "failed";
  last_error: string | null;
};

export type DriverSessionEligibleParcel = {
  user_id: string;
  session_id: string;
  tracking_number: string;
  version: number;
};

export type DriverSessionScanAction = {
  id: string;
  user_id: string;
  session_id: string;
  tracking_number: string;
  expected_version: number;
  created_at: string;
  attempts: number;
  state: "pending" | "failed";
  last_error: string | null;
};

const DATABASE_NAME = "alramsha-offline-outbox";
const DATABASE_VERSION = 3;
const STORE_NAME = "warehouse_actions";
const DRIVER_STORE_NAME = "driver_actions";
const DRIVER_SCAN_STORE_NAME = "driver_session_scans";
const DRIVER_PARCEL_CACHE_STORE_NAME = "driver_session_parcels";

function openOutbox(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    if (typeof indexedDB === "undefined") {
      reject(new Error("offline_storage_unavailable"));
      return;
    }
    const request = indexedDB.open(DATABASE_NAME, DATABASE_VERSION);
    request.onupgradeneeded = () => {
      const db = request.result;
      if (!db.objectStoreNames.contains(STORE_NAME)) {
        const store = db.createObjectStore(STORE_NAME, { keyPath: "id" });
        store.createIndex("user_id", "user_id", { unique: false });
      }
      if (!db.objectStoreNames.contains(DRIVER_STORE_NAME)) {
        const store = db.createObjectStore(DRIVER_STORE_NAME, { keyPath: "id" });
        store.createIndex("user_id", "user_id", { unique: false });
      }
      if (!db.objectStoreNames.contains(DRIVER_SCAN_STORE_NAME)) {
        const store = db.createObjectStore(DRIVER_SCAN_STORE_NAME, { keyPath: "id" });
        store.createIndex("user_id", "user_id", { unique: false });
      }
      if (!db.objectStoreNames.contains(DRIVER_PARCEL_CACHE_STORE_NAME)) {
        const store = db.createObjectStore(DRIVER_PARCEL_CACHE_STORE_NAME, {
          keyPath: ["user_id", "session_id", "tracking_number"],
        });
        store.createIndex("user_id", "user_id", { unique: false });
      }
    };
    request.onsuccess = () => {
      request.result.onversionchange = () => request.result.close();
      resolve(request.result);
    };
    request.onerror = () => reject(request.error ?? new Error("offline_storage_open_failed"));
  });
}

export async function listDriverSessionEligibleParcels(
  userId: string,
  sessionId: string,
): Promise<DriverSessionEligibleParcel[]> {
  const db = await openOutbox();
  try {
    const transaction = db.transaction(DRIVER_PARCEL_CACHE_STORE_NAME, "readonly");
    const request = transaction.objectStore(DRIVER_PARCEL_CACHE_STORE_NAME).index("user_id").getAll(userId);
    const rows = await new Promise<DriverSessionEligibleParcel[]>((resolve, reject) => {
      request.onsuccess = () => resolve(request.result as DriverSessionEligibleParcel[]);
      request.onerror = () => reject(request.error ?? new Error("offline_storage_read_failed"));
    });
    await transactionDone(transaction);
    return rows.filter((row) => row.session_id === sessionId).sort((a, b) => a.tracking_number.localeCompare(b.tracking_number));
  } finally { db.close(); }
}

export async function replaceDriverSessionEligibleParcels(
  userId: string,
  sessionId: string,
  rows: DriverSessionEligibleParcel[],
): Promise<void> {
  const db = await openOutbox();
  try {
    const transaction = db.transaction(DRIVER_PARCEL_CACHE_STORE_NAME, "readwrite");
    const store = transaction.objectStore(DRIVER_PARCEL_CACHE_STORE_NAME);
    const request = store.index("user_id").openCursor(IDBKeyRange.only(userId));
    request.onsuccess = () => {
      const cursor = request.result;
      if (cursor) {
        const parcel = cursor.value as DriverSessionEligibleParcel;
        if (parcel.session_id === sessionId) cursor.delete();
        cursor.continue();
      } else {
        for (const row of rows) {
          if (row.user_id === userId && row.session_id === sessionId) store.put(row);
        }
      }
    };
    await transactionDone(transaction);
  } finally { db.close(); }
}

export async function listDriverSessionScanActions(userId: string): Promise<DriverSessionScanAction[]> {
  const db = await openOutbox();
  try {
    const transaction = db.transaction(DRIVER_SCAN_STORE_NAME, "readonly");
    const request = transaction.objectStore(DRIVER_SCAN_STORE_NAME).index("user_id").getAll(userId);
    const rows = await new Promise<DriverSessionScanAction[]>((resolve, reject) => {
      request.onsuccess = () => resolve(request.result as DriverSessionScanAction[]);
      request.onerror = () => reject(request.error ?? new Error("offline_storage_read_failed"));
    });
    await transactionDone(transaction);
    return rows.sort((a, b) => a.created_at.localeCompare(b.created_at));
  } finally { db.close(); }
}

export async function saveDriverSessionScanAction(action: DriverSessionScanAction): Promise<void> {
  const db = await openOutbox();
  try {
    const transaction = db.transaction(DRIVER_SCAN_STORE_NAME, "readwrite");
    transaction.objectStore(DRIVER_SCAN_STORE_NAME).put(action);
    await transactionDone(transaction);
  } finally { db.close(); }
}

export async function removeDriverSessionScanAction(id: string, userId: string): Promise<void> {
  const db = await openOutbox();
  try {
    const transaction = db.transaction(DRIVER_SCAN_STORE_NAME, "readwrite");
    const store = transaction.objectStore(DRIVER_SCAN_STORE_NAME);
    const request = store.get(id);
    request.onsuccess = () => {
      const action = request.result as DriverSessionScanAction | undefined;
      if (action?.user_id === userId) store.delete(id);
    };
    await transactionDone(transaction);
  } finally { db.close(); }
}

export type DriverSessionScanSyncResult = { completed: number; markedForReview: number; deferred: boolean };

export async function synchronizeDriverSessionScans(
  userId: string,
  submit: (action: DriverSessionScanAction) => Promise<unknown>,
): Promise<DriverSessionScanSyncResult> {
  const actions = await listDriverSessionScanActions(userId);
  const result: DriverSessionScanSyncResult = { completed: 0, markedForReview: 0, deferred: false };
  for (const action of actions) {
    if (action.state === "failed") continue;
    try {
      await submit(action);
      await removeDriverSessionScanAction(action.id, userId);
      result.completed += 1;
    } catch (cause) {
      const status = typeof cause === "object" && cause !== null && "status" in cause
        ? Number((cause as { status: unknown }).status)
        : null;
      const permanent = status !== null && status >= 400 && status < 500 && status !== 401 && status !== 429;
      await saveDriverSessionScanAction({
        ...action,
        attempts: action.attempts + 1,
        state: permanent ? "failed" : "pending",
        last_error: cause instanceof Error ? cause.message : "sync_failed",
      });
      if (permanent) { result.markedForReview += 1; continue; }
      result.deferred = true;
      break;
    }
  }
  return result;
}

export async function listDriverAttemptActions(userId: string): Promise<DriverAttemptAction[]> {
  const db = await openOutbox();
  try {
    const transaction = db.transaction(DRIVER_STORE_NAME, "readonly");
    const request = transaction.objectStore(DRIVER_STORE_NAME).index("user_id").getAll(userId);
    const rows = await new Promise<DriverAttemptAction[]>((resolve, reject) => {
      request.onsuccess = () => resolve(request.result as DriverAttemptAction[]);
      request.onerror = () => reject(request.error ?? new Error("offline_storage_read_failed"));
    });
    await transactionDone(transaction);
    return rows.sort((a, b) => a.created_at.localeCompare(b.created_at));
  } finally { db.close(); }
}

export async function saveDriverAttemptAction(action: DriverAttemptAction): Promise<void> {
  const db = await openOutbox();
  try {
    const transaction = db.transaction(DRIVER_STORE_NAME, "readwrite");
    transaction.objectStore(DRIVER_STORE_NAME).put(action);
    await transactionDone(transaction);
  } finally { db.close(); }
}

export async function removeDriverAttemptAction(id: string, userId: string): Promise<void> {
  const db = await openOutbox();
  try {
    const transaction = db.transaction(DRIVER_STORE_NAME, "readwrite");
    const store = transaction.objectStore(DRIVER_STORE_NAME);
    const request = store.get(id);
    request.onsuccess = () => {
      const action = request.result as DriverAttemptAction | undefined;
      if (action?.user_id === userId) store.delete(id);
    };
    await transactionDone(transaction);
  } finally { db.close(); }
}

export type DriverSyncResult = { completed: number; markedForReview: number; deferred: boolean };

/** Replays failed delivery records in capture order; successful delivery/payment is never queued offline. */
export async function synchronizeDriverAttemptActions(
  userId: string,
  submit: (action: DriverAttemptAction) => Promise<unknown>,
): Promise<DriverSyncResult> {
  const actions = await listDriverAttemptActions(userId);
  const result: DriverSyncResult = { completed: 0, markedForReview: 0, deferred: false };
  const blockedParcels = new Set<string>();
  for (const action of actions) {
    if (action.state === "failed") { blockedParcels.add(action.parcel_id); continue; }
    if (blockedParcels.has(action.parcel_id)) {
      await saveDriverAttemptAction({ ...action, state: "failed", last_error: "parcel_sequence_blocked" });
      result.markedForReview += 1;
      result.deferred = true;
      continue;
    }
    try {
      await submit(action);
      await removeDriverAttemptAction(action.id, userId);
      result.completed += 1;
    } catch (cause) {
      const status = typeof cause === "object" && cause !== null && "status" in cause
        ? Number((cause as { status: unknown }).status)
        : null;
      const permanent = status !== null && status >= 400 && status < 500 && status !== 401 && status !== 429;
      await saveDriverAttemptAction({
        ...action,
        attempts: action.attempts + 1,
        state: permanent ? "failed" : "pending",
        last_error: cause instanceof Error ? cause.message : "sync_failed",
      });
      if (permanent) {
        result.markedForReview += 1;
        blockedParcels.add(action.parcel_id);
        continue;
      }
      result.deferred = true;
      break;
    }
  }
  return result;
}

function transactionDone(transaction: IDBTransaction): Promise<void> {
  return new Promise((resolve, reject) => {
    transaction.oncomplete = () => resolve();
    transaction.onerror = () => reject(transaction.error ?? new Error("offline_storage_failed"));
    transaction.onabort = () => reject(transaction.error ?? new Error("offline_storage_aborted"));
  });
}

export async function listWarehouseActions(userId: string): Promise<OutboxAction[]> {
  const db = await openOutbox();
  try {
    const transaction = db.transaction(STORE_NAME, "readonly");
    const request = transaction.objectStore(STORE_NAME).index("user_id").getAll(userId);
    const rows = await new Promise<OutboxAction[]>((resolve, reject) => {
      request.onsuccess = () => resolve(request.result as OutboxAction[]);
      request.onerror = () => reject(request.error ?? new Error("offline_storage_read_failed"));
    });
    await transactionDone(transaction);
    return rows.sort((a, b) => a.created_at.localeCompare(b.created_at));
  } finally {
    db.close();
  }
}

export async function saveWarehouseAction(action: OutboxAction): Promise<void> {
  const db = await openOutbox();
  try {
    const transaction = db.transaction(STORE_NAME, "readwrite");
    transaction.objectStore(STORE_NAME).put(action);
    await transactionDone(transaction);
  } finally {
    db.close();
  }
}

export async function removeWarehouseAction(id: string, userId: string): Promise<void> {
  const db = await openOutbox();
  try {
    const transaction = db.transaction(STORE_NAME, "readwrite");
    const store = transaction.objectStore(STORE_NAME);
    const request = store.get(id);
    request.onsuccess = () => {
      const action = request.result as OutboxAction | undefined;
      if (action?.user_id === userId) store.delete(id);
    };
    await transactionDone(transaction);
  } finally {
    db.close();
  }
}

export type WarehouseSyncResult = {
  completed: number;
  markedForReview: number;
  deferred: boolean;
};

/** Replays the user's queue in order; transient failures pause later actions. */
export async function synchronizeWarehouseActions(
  userId: string,
  submit: (action: OutboxAction) => Promise<unknown>,
): Promise<WarehouseSyncResult> {
  const actions = await listWarehouseActions(userId);
  const result: WarehouseSyncResult = { completed: 0, markedForReview: 0, deferred: false };
  const blockedManifestIds = new Set<string>();
  for (const action of actions) {
    const manifestId = action.path.match(/^\/warehouse\/manifests\/([^/]+)\/receipts$/)?.[1];
    if (action.state === "failed") {
      if (manifestId) blockedManifestIds.add(manifestId);
      continue;
    }
    if (manifestId && blockedManifestIds.has(manifestId)) {
      await saveWarehouseAction({ ...action, state: "failed", last_error: "manifest_sequence_blocked" });
      result.markedForReview += 1;
      result.deferred = true;
      continue;
    }
    try {
      await submit(action);
      await removeWarehouseAction(action.id, userId);
      result.completed += 1;
    } catch (cause) {
      const status = typeof cause === "object" && cause !== null && "status" in cause
        ? Number((cause as { status: unknown }).status)
        : null;
      const permanent = status !== null && status >= 400 && status < 500 && status !== 401 && status !== 429;
      await saveWarehouseAction({
        ...action,
        attempts: action.attempts + 1,
        state: permanent ? "failed" : "pending",
        last_error: cause instanceof Error ? cause.message : "sync_failed",
      });
      if (permanent) {
        result.markedForReview += 1;
        if (manifestId) blockedManifestIds.add(manifestId);
        continue;
      }
      result.deferred = true;
      break;
    }
  }
  return result;
}
