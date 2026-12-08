# Driver Operations API — Early Backend Slice

> In the owner-supplied complete specification, Phase 3 is the Driver Android App and Phase 4 is the Warehouse Android App. This backend driver slice was built before that specification was supplied; it does not complete either application phase. See [the requirements crosswalk](REQUIREMENTS-CROSSWALK.md).

## Owner decisions implemented

- A delivered attempt requires a scanned QR value. The API stores its SHA-256 digest and does not return or retain the raw scanned value.
- A failed attempt requires notes and one of two categories: `recipient_unavailable` (“Not available to receive”) or `other`.
- Each parcel can have no more than two dispatched delivery attempts. Attempts are created atomically when a run is dispatched.
- A sender or recipient customer can be recorded as authorizing a return. The system records the staff member who entered the authorization and a client event ID.

## Implemented API

| Method and path | Permission | Purpose |
|---|---|---|
| `GET /api/v1/runs` | `delivery.operate` | List runs assigned to the current driver |
| `GET /api/v1/runs/{id}` | `delivery.operate` | Read assigned parcels and recipient delivery contact details |
| `POST /api/v1/runs` | `delivery.manage` | Create a station run and assign an active driver |
| `POST /api/v1/runs/{id}/parcels` | `delivery.manage` | Add eligible destination-station parcels |
| `POST /api/v1/runs/{id}/dispatch` | `delivery.manage` | Dispatch run, start attempts, transition parcels to `out_for_delivery` atomically |
| `POST /api/v1/runs/{id}/parcels/{parcel_id}/attempt` | `delivery.operate` | Complete an attempt as delivered with QR evidence or failed with category and notes |
| `POST /api/v1/parcels/{id}/return-authorizations` | `return.record` | Record sender/recipient authorization |
| `POST /api/v1/parcels/{id}/return-dispatch` | `return.dispatch` | Dispatch an authorized return |

Each attempt and transition is version checked and idempotent by client event ID. Reaching attempt two prevents another run dispatch for that parcel.

## Open security and product decision

The QR value is currently treated as evidence submitted by the authenticated driver. Its digest provides a non-reversible audit fingerprint, but the API does not validate a signed/customer-issued token. Likewise, staff records the customer return authorization, but no customer login, OTP, or signature flow was specified; customer identity is not independently verified. Define those trust mechanisms before production.

Driver assignment requires an active user with `delivery.operate`; the user may be station assigned or a global operator. Run detail exposes recipient contact fields only to the assigned driver (and future management permission handling should be reviewed before exposing it to managers).

## Validation

The automated tests cover run assignment/read, QR-required delivery, failed attempt notes/categories, the two-attempt cap, and return authorization/dispatch. The local driver smoke script exercises these against a running API and preserves clearly labeled test records.
