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
const DATABASE_VERSION = 4;
const STORE_NAME = "warehouse_actions";
const DRIVER_STORE_NAME = "driver_actions";
const DRIVER_SCAN_STORE_NAME = "driver_session_scans";
const DRIVER_PARCEL_CACHE_STORE_NAME = "driver_session_parcels";
const ENCRYPTED_WAREHOUSE_STORE = "warehouse_actions_encrypted";
const ENCRYPTED_DRIVER_STORE = "driver_actions_encrypted";
const ENCRYPTED_DRIVER_SCAN_STORE = "driver_session_scans_encrypted";
const ENCRYPTED_DRIVER_PARCEL_CACHE_STORE = "driver_session_parcels_encrypted";
const KEY_STORE = "offline_encryption_keys";
const META_STORE = "offline_metadata";
const LEGACY_MIGRATION_KEY = "version_3_data_encrypted";

type EncryptedRecord = {
  id: string;
  user_id: string;
  iv: ArrayBuffer;
  ciphertext: ArrayBuffer;
};

const LEGACY_STORES = [
  STORE_NAME,
  DRIVER_STORE_NAME,
  DRIVER_SCAN_STORE_NAME,
  DRIVER_PARCEL_CACHE_STORE_NAME,
] as const;
const ENCRYPTED_STORES = [
  ENCRYPTED_WAREHOUSE_STORE,
  ENCRYPTED_DRIVER_STORE,
  ENCRYPTED_DRIVER_SCAN_STORE,
  ENCRYPTED_DRIVER_PARCEL_CACHE_STORE,
] as const;

function cryptoProvider(): Crypto {
  if (!globalThis.crypto?.subtle || !globalThis.crypto.getRandomValues) {
    throw new Error("offline_encryption_unavailable");
  }
  return globalThis.crypto;
}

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
      for (const storeName of ENCRYPTED_STORES) {
        if (!db.objectStoreNames.contains(storeName)) {
          const store = db.createObjectStore(storeName, { keyPath: "id" });
          store.createIndex("user_id", "user_id", { unique: false });
        }
      }
      if (!db.objectStoreNames.contains(KEY_STORE)) db.createObjectStore(KEY_STORE, { keyPath: "user_id" });
      if (!db.objectStoreNames.contains(META_STORE)) db.createObjectStore(META_STORE, { keyPath: "key" });
    };
    request.onsuccess = () => {
      request.result.onversionchange = () => request.result.close();
      void migrateLegacyData(request.result).then(
        () => resolve(request.result),
        (error: unknown) => {
          request.result.close();
          reject(error);
        },
      );
    };
    request.onerror = () => reject(request.error ?? new Error("offline_storage_open_failed"));
  });
}

async function encryptionKey(db: IDBDatabase, userId: string): Promise<CryptoKey> {
  // Persist a non-exportable origin-bound key so the queue is never written as plaintext.
  // This does not protect data from malicious scripts running under the app's own origin.
  cryptoProvider();
  const read = () => new Promise<CryptoKey | undefined>((resolve, reject) => {
    const transaction = db.transaction(KEY_STORE, "readonly");
    const request = transaction.objectStore(KEY_STORE).get(userId);
    request.onsuccess = () => resolve((request.result as { key?: CryptoKey } | undefined)?.key);
    request.onerror = () => reject(request.error ?? new Error("offline_key_read_failed"));
  });
  const existing = await read();
  if (existing) return existing;

  const generated = await cryptoProvider().subtle.generateKey(
    { name: "AES-GCM", length: 256 },
    false,
    ["encrypt", "decrypt"],
  );
  try {
    const transaction = db.transaction(KEY_STORE, "readwrite");
    transaction.objectStore(KEY_STORE).add({ user_id: userId, key: generated });
    await transactionDone(transaction);
    return generated;
  } catch {
    // Another open tab may have created this user's key first.
    const racedKey = await read();
    if (racedKey) return racedKey;
    throw new Error("offline_key_write_failed");
  }
}

function randomRecordId(): string {
  const bytes = cryptoProvider().getRandomValues(new Uint8Array(16));
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
}

async function encryptRecord<T extends { user_id: string }>(
  db: IDBDatabase,
  value: T,
  id = "id" in value && typeof value.id === "string" ? value.id : randomRecordId(),
): Promise<EncryptedRecord> {
  const provider = cryptoProvider();
  const key = await encryptionKey(db, value.user_id);
  const ivBytes = provider.getRandomValues(new Uint8Array(new ArrayBuffer(12)));
  const iv = ivBytes.buffer as ArrayBuffer;
  const plaintext = new TextEncoder().encode(JSON.stringify(value));
  const ciphertext = await provider.subtle.encrypt({ name: "AES-GCM", iv }, key, plaintext);
  return { id, user_id: value.user_id, iv, ciphertext };
}

async function decryptRecord<T>(db: IDBDatabase, record: EncryptedRecord): Promise<T> {
  const key = await encryptionKey(db, record.user_id);
  const plaintext = await cryptoProvider().subtle.decrypt(
    { name: "AES-GCM", iv: record.iv },
    key,
    record.ciphertext,
  );
  const value = JSON.parse(new TextDecoder().decode(plaintext)) as T & { user_id?: string };
  if (value.user_id !== record.user_id) throw new Error("offline_record_owner_mismatch");
  return value;
}

function readAll<T>(db: IDBDatabase, storeName: string): Promise<T[]> {
  return new Promise((resolve, reject) => {
    const transaction = db.transaction(storeName, "readonly");
    const request = transaction.objectStore(storeName).getAll();
    request.onsuccess = () => resolve(request.result as T[]);
    request.onerror = () => reject(request.error ?? new Error("offline_storage_read_failed"));
  });
}

async function migrateLegacyData(db: IDBDatabase): Promise<void> {
  const marker = await new Promise<boolean>((resolve, reject) => {
    const transaction = db.transaction(META_STORE, "readonly");
    const request = transaction.objectStore(META_STORE).get(LEGACY_MIGRATION_KEY);
    request.onsuccess = () => resolve(Boolean((request.result as { complete?: boolean } | undefined)?.complete));
    request.onerror = () => reject(request.error ?? new Error("offline_migration_state_read_failed"));
  });
  if (marker) return;

  const legacyRows = await Promise.all(LEGACY_STORES.map((store) => readAll<Record<string, unknown>>(db, store)));
  const encryptedRows = await Promise.all(legacyRows.map(async (rows) => Promise.all(rows.map(async (row) => {
    if (typeof row.user_id !== "string") throw new Error("offline_legacy_owner_missing");
    const stableId = typeof row.id === "string" ? row.id : `legacy-${randomRecordId()}`;
    return encryptRecord(db, row as { user_id: string }, stableId);
  }))));

  await new Promise<void>((resolve, reject) => {
    const stores = [...LEGACY_STORES, ...ENCRYPTED_STORES, META_STORE];
    const transaction = db.transaction(stores, "readwrite");
    const stateRequest = transaction.objectStore(META_STORE).get(LEGACY_MIGRATION_KEY);
    stateRequest.onsuccess = () => {
      if ((stateRequest.result as { complete?: boolean } | undefined)?.complete) return;
      LEGACY_STORES.forEach((storeName, index) => {
        const destination = transaction.objectStore(ENCRYPTED_STORES[index]);
        for (const record of encryptedRows[index]) destination.put(record);
        transaction.objectStore(storeName).clear();
      });
      transaction.objectStore(META_STORE).put({ key: LEGACY_MIGRATION_KEY, complete: true });
    };
    stateRequest.onerror = () => transaction.abort();
    transaction.oncomplete = () => resolve();
    transaction.onerror = () => reject(transaction.error ?? new Error("offline_migration_failed"));
    transaction.onabort = () => reject(transaction.error ?? new Error("offline_migration_aborted"));
  });
}

async function listEncryptedForUser<T>(db: IDBDatabase, storeName: string, userId: string): Promise<T[]> {
  const rows = await encryptedRecordsForUser(db, storeName, userId);
  return Promise.all(rows.map((row) => decryptRecord<T>(db, row)));
}

async function encryptedRecordsForUser(
  db: IDBDatabase,
  storeName: string,
  userId: string,
): Promise<EncryptedRecord[]> {
  const rows = await new Promise<EncryptedRecord[]>((resolve, reject) => {
    const transaction = db.transaction(storeName, "readonly");
    const request = transaction.objectStore(storeName).index("user_id").getAll(userId);
    request.onsuccess = () => resolve(request.result as EncryptedRecord[]);
    request.onerror = () => reject(request.error ?? new Error("offline_storage_read_failed"));
  });
  return rows;
}

async function saveEncrypted<T extends { user_id: string }>(
  db: IDBDatabase,
  storeName: string,
  value: T,
  id?: string,
): Promise<void> {
  const row = await encryptRecord(db, value, id);
  const transaction = db.transaction(storeName, "readwrite");
  transaction.objectStore(storeName).put(row);
  await transactionDone(transaction);
}

function removeEncrypted(id: string, userId: string, storeName: string): Promise<void> {
  return withOutbox(async (db) => {
    const transaction = db.transaction(storeName, "readwrite");
    const store = transaction.objectStore(storeName);
    const request = store.get(id);
    request.onsuccess = () => {
      const record = request.result as EncryptedRecord | undefined;
      if (record?.user_id === userId) store.delete(id);
    };
    await transactionDone(transaction);
  });
}

async function withOutbox<T>(action: (db: IDBDatabase) => Promise<T>): Promise<T> {
  const db = await openOutbox();
  try {
    return await action(db);
  } finally {
    db.close();
  }
}

export async function listDriverSessionEligibleParcels(
  userId: string,
  sessionId: string,
): Promise<DriverSessionEligibleParcel[]> {
  return withOutbox(async (db) => (await listEncryptedForUser<DriverSessionEligibleParcel>(
    db, ENCRYPTED_DRIVER_PARCEL_CACHE_STORE, userId,
  )).filter((row) => row.session_id === sessionId)
    .sort((a, b) => a.tracking_number.localeCompare(b.tracking_number)));
}

export async function replaceDriverSessionEligibleParcels(
  userId: string,
  sessionId: string,
  rows: DriverSessionEligibleParcel[],
): Promise<void> {
  return withOutbox(async (db) => {
    const existingRecords = await encryptedRecordsForUser(
      db, ENCRYPTED_DRIVER_PARCEL_CACHE_STORE, userId,
    );
    const existing = await Promise.all(existingRecords.map((record) =>
      decryptRecord<DriverSessionEligibleParcel>(db, record)));
    const toSave = rows.filter((row) => row.user_id === userId && row.session_id === sessionId);
    const toRemoveIds = existingRecords.filter((_, index) =>
      existing[index].session_id === sessionId).map((record) => record.id);
    const encrypted = await Promise.all(toSave.map((row) => encryptRecord(db, row)));
    const transaction = db.transaction(ENCRYPTED_DRIVER_PARCEL_CACHE_STORE, "readwrite");
    const store = transaction.objectStore(ENCRYPTED_DRIVER_PARCEL_CACHE_STORE);
    toRemoveIds.forEach((id) => store.delete(id));
    encrypted.forEach((record) => store.put(record));
    await transactionDone(transaction);
  });
}

export async function listDriverSessionScanActions(userId: string): Promise<DriverSessionScanAction[]> {
  return withOutbox(async (db) => (await listEncryptedForUser<DriverSessionScanAction>(
    db, ENCRYPTED_DRIVER_SCAN_STORE, userId,
  )).sort((a, b) => a.created_at.localeCompare(b.created_at)));
}

export async function saveDriverSessionScanAction(action: DriverSessionScanAction): Promise<void> {
  return withOutbox((db) => saveEncrypted(db, ENCRYPTED_DRIVER_SCAN_STORE, action, action.id));
}

export async function removeDriverSessionScanAction(id: string, userId: string): Promise<void> {
  return removeEncrypted(id, userId, ENCRYPTED_DRIVER_SCAN_STORE);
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
  return withOutbox(async (db) => (await listEncryptedForUser<DriverAttemptAction>(
    db, ENCRYPTED_DRIVER_STORE, userId,
  )).sort((a, b) => a.created_at.localeCompare(b.created_at)));
}

export async function saveDriverAttemptAction(action: DriverAttemptAction): Promise<void> {
  return withOutbox((db) => saveEncrypted(db, ENCRYPTED_DRIVER_STORE, action, action.id));
}

export async function removeDriverAttemptAction(id: string, userId: string): Promise<void> {
  return removeEncrypted(id, userId, ENCRYPTED_DRIVER_STORE);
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
  return withOutbox(async (db) => (await listEncryptedForUser<OutboxAction>(
    db, ENCRYPTED_WAREHOUSE_STORE, userId,
  )).sort((a, b) => a.created_at.localeCompare(b.created_at)));
}

export async function saveWarehouseAction(action: OutboxAction): Promise<void> {
  return withOutbox((db) => saveEncrypted(db, ENCRYPTED_WAREHOUSE_STORE, action, action.id));
}

export async function removeWarehouseAction(id: string, userId: string): Promise<void> {
  return removeEncrypted(id, userId, ENCRYPTED_WAREHOUSE_STORE);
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
