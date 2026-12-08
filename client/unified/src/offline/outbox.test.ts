import "fake-indexeddb/auto";
import { beforeEach, describe, expect, it } from "vitest";
import {
  listWarehouseActions,
  removeWarehouseAction,
  saveWarehouseAction,
  synchronizeWarehouseActions,
  type OutboxAction,
} from "./outbox";

const databaseName = "alramsha-offline-outbox";

function deleteOutbox(): Promise<void> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.deleteDatabase(databaseName);
    request.onsuccess = () => resolve();
    request.onerror = () => reject(request.error);
    request.onblocked = () => reject(new Error("outbox_database_blocked"));
  });
}

function action(overrides: Partial<OutboxAction> = {}): OutboxAction {
  return {
    id: "event-one",
    user_id: "operator-one",
    station_id: "station-one",
    path: "/warehouse/local-receipts",
    payload: {
      tracking_number: "TRACK-001",
      expected_version: 2,
      client_event_id: "event-one",
    },
    created_at: "2026-12-07T10:00:00.000Z",
    attempts: 0,
    state: "pending",
    last_error: null,
    ...overrides,
  };
}

describe("warehouse offline outbox", () => {
  beforeEach(async () => {
    await deleteOutbox();
  });

  it("persists scans and keeps them isolated by operator", async () => {
    await saveWarehouseAction(action());
    await saveWarehouseAction(action({ id: "event-two", user_id: "operator-two" }));

    const firstOperator = await listWarehouseActions("operator-one");
    const secondOperator = await listWarehouseActions("operator-two");

    expect(firstOperator.map((row) => row.id)).toEqual(["event-one"]);
    expect(secondOperator.map((row) => row.id)).toEqual(["event-two"]);
  });

  it("updates retry state and only allows its owner to discard an action", async () => {
    await saveWarehouseAction(action());
    await saveWarehouseAction(action({ attempts: 1, state: "failed", last_error: "stale_parcel_version" }));

    await removeWarehouseAction("event-one", "operator-two");
    expect(await listWarehouseActions("operator-one")).toHaveLength(1);

    await removeWarehouseAction("event-one", "operator-one");
    expect(await listWarehouseActions("operator-one")).toHaveLength(0);
  });

  it("orders a user’s pending actions by capture time", async () => {
    await saveWarehouseAction(action({ id: "later", payload: { ...action().payload, client_event_id: "later" }, created_at: "2026-12-07T10:02:00.000Z" }));
    await saveWarehouseAction(action({ id: "earlier", payload: { ...action().payload, client_event_id: "earlier" }, created_at: "2026-12-07T10:01:00.000Z" }));

    expect((await listWarehouseActions("operator-one")).map((row) => row.id)).toEqual([
      "earlier",
      "later",
    ]);
  });

  it("replays the identical event and payload, then removes an accepted scan", async () => {
    const original = action();
    await saveWarehouseAction(original);
    const submitted: OutboxAction[] = [];

    const result = await synchronizeWarehouseActions("operator-one", async (row) => {
      submitted.push(row);
    });

    expect(result).toEqual({ completed: 1, markedForReview: 0, deferred: false });
    expect(submitted).toEqual([original]);
    expect(await listWarehouseActions("operator-one")).toEqual([]);
  });

  it("marks a stale-version conflict for review and proceeds to later scans", async () => {
    await saveWarehouseAction(action());
    await saveWarehouseAction(action({
      id: "event-two",
      payload: { ...action().payload, client_event_id: "event-two" },
      created_at: "2026-12-07T10:01:00.000Z",
    }));
    const submitted: string[] = [];

    const result = await synchronizeWarehouseActions("operator-one", async (row) => {
      submitted.push(row.id);
      if (row.id === "event-one") {
        throw Object.assign(new Error("stale_parcel_version"), { status: 409 });
      }
    });

    expect(submitted).toEqual(["event-one", "event-two"]);
    expect(result).toEqual({ completed: 1, markedForReview: 1, deferred: false });
    const remaining = await listWarehouseActions("operator-one");
    expect(remaining).toHaveLength(1);
    expect(remaining[0]).toMatchObject({ id: "event-one", state: "failed", attempts: 1 });
  });

  it("keeps a transiently failed scan pending and pauses later scans", async () => {
    await saveWarehouseAction(action());
    await saveWarehouseAction(action({
      id: "event-two",
      payload: { ...action().payload, client_event_id: "event-two" },
      created_at: "2026-12-07T10:01:00.000Z",
    }));
    const submitted: string[] = [];

    const result = await synchronizeWarehouseActions("operator-one", async (row) => {
      submitted.push(row.id);
      throw Object.assign(new Error("api_unavailable"), { status: 503 });
    });

    expect(submitted).toEqual(["event-one"]);
    expect(result).toEqual({ completed: 0, markedForReview: 0, deferred: true });
    expect(await listWarehouseActions("operator-one")).toMatchObject([
      { id: "event-one", state: "pending", attempts: 1 },
      { id: "event-two", state: "pending", attempts: 0 },
    ]);
  });
});
