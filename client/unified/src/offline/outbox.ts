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

const DATABASE_NAME = "alramsha-offline-outbox";
const DATABASE_VERSION = 1;
const STORE_NAME = "warehouse_actions";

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
    };
    request.onsuccess = () => {
      request.result.onversionchange = () => request.result.close();
      resolve(request.result);
    };
    request.onerror = () => reject(request.error ?? new Error("offline_storage_open_failed"));
  });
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
