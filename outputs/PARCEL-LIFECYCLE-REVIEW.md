# Parcel Lifecycle Review

**Status:** User decisions for delivery proof, failure reasons, attempts, and return authorization are recorded below. The technical transition graph remains provisional where noted.

| Current state | Allowed next state(s) | Implementation note |
|---|---|---|
| registered | collected, cancelled | Collection batch records collection. Cancellation is currently allowed before dispatch. |
| collected | at_origin_station, cancelled | Station receiving records the handoff. |
| at_origin_station | sorted, cancelled | Sort scan captures an optional operator-entered lane. |
| sorted | in_transit | Only manifest dispatch performs this transition in the warehouse workflow. |
| in_transit | at_destination_station | Destination manifest receipt records normal or damaged condition. |
| at_destination_station | out_for_delivery, return_in_transit | Delivery and return handling remain future work. |
| out_for_delivery | delivered, delivery_failed | Delivery completion requires a QR scan. A failed attempt requires a reason category and notes. |
| delivery_failed | out_for_delivery, at_destination_station | Maximum two delivery attempts per parcel. |
| return_in_transit | returned_to_sender | Return authorization and custody rules remain open. |
| delivered, cancelled, returned_to_sender | no transitions | Terminal in this provisional baseline. |

## Persisted-to-spec status mapping

The API keeps the existing lowercase database values and exposes `canonical_status` for client compatibility. No destructive rename has been made.

| Persisted status | API canonical status | Note |
|---|---|---|
| `registered` | `BOOKED` | Initial booking state. |
| `collected` | `COLLECTED` | Driver or station collection recorded. |
| `at_origin_station` | `WAREHOUSE_RECEIVED` | Existing name is retained for compatibility. |
| `sorted` | `SORTED` | Warehouse sort recorded. |
| `in_transit` | `DISPATCHED` | Manifest dispatch recorded. |
| `at_destination_station` | `AT_DESTINATION_STATION` | Destination receipt recorded. |
| `ready_for_collection` | `READY_FOR_COLLECTION` | Distribution scan marks it ready. |
| `collected_by_recipient` | `COLLECTED_BY_RECIPIENT` | Recipient pickup QR consumed. |
| `out_for_delivery` | `OUT_FOR_DELIVERY` | Delivery run dispatched. |
| `delivered` | `DELIVERED` | Driver delivery recorded with QR evidence digest. |
| `delivery_failed` | `DELIVERY_ATTEMPTED` | Failed attempt with reason and notes. |
| `cancelled` | `CANCELLED` | Cancellation cutoff remains undecided. |
| `return_in_transit` | `RETURN_IN_TRANSIT` | Return dispatch recorded. |
| `returned_to_sender` | `RETURNED_TO_SENDER` | Return receipt recorded. |

The specification's `AT_ORIGIN_WAREHOUSE` has no separate persisted equivalent today; adding a distinct transition would change operational semantics and is deferred for owner review. Other specification-only exception states (`COLLECTION_EXPIRED`, `RETURN_REQUESTED`, `LOST`, `DAMAGED`, `ON_HOLD`) also lack persisted states and need approved transition rules before implementation.

## Warehouse behavior implemented in Phase 3

- Collection batches scan registered parcels into `collected`; batches can be closed and repeated scan event IDs are idempotent.
- Station receiving moves collected parcels to `at_origin_station`; sorting moves them to `sorted` with an optional lane value.
- A draft manifest accepts only sorted parcels matching its source and destination stations. Dispatch atomically records parcel transitions to `in_transit` and is idempotent by dispatch event ID.
- Destination scans record expected, extra, and damaged arrivals. Closing a receipt creates explicit missing variance rows for expected parcels that were not scanned. Manifest summaries expose expected, received, missing, extra, and damaged tracking numbers.
- Permission checks and the assigned station field scope station-bound users. Users without a station assignment are currently treated as network-wide operators; that policy needs review.

## Owner decisions recorded

- Successful delivery proof: scan a QR code. The API stores a SHA-256 digest of the scanned value rather than the raw value.
- Driver failure categories: `recipient_unavailable` or `other`. Drivers add explanatory notes for a failed attempt.
- Maximum delivery attempts: two per parcel.
- Return authorization: customer. The system records the customer identity and staff member recording consent; no customer authentication/OTP channel has been specified, so the system cannot independently verify who gave the consent.

## Decisions still needed

Confirm cancellation cutoff, whether damaged parcels may proceed to delivery, route/lane rules, custody evidence for collection and dispatch, and a customer identity verification method for return authorization. No financial amounts or fee rules were added.
