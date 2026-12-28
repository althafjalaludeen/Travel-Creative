# TravelCreative V2 — Synchronization API Contract

## 1. Architecture Overview
TravelCreative V2 uses an authoritative Django REST Framework + PostgreSQL backend with organization-scoped synchronization endpoints under `/api/sync/`. All mutations flow through centralized domain services (`bookings/services.py`, `reminders/services.py`) and record commit-ordered changes in `SyncChange` alongside `OrganizationSyncState.latest_cursor`.

## 2. Authoritative Server Principle
The Django backend is the sole source of truth for business validation, booking references, reminder generation, permissions, and version increments. Clients never write directly to PostgreSQL or Neon.

## 3. Permanent UUID Identity
Every synchronized record carries an immutable UUID `sync_id` alongside its integer database primary key:
- Entities: `DESTINATION`, `HOTEL`, `BOOKING` (aggregate root including nested `ItineraryStop`s with their own `sync_id`), and `REMINDER`.
- Offline clients may generate permanent `sync_id` UUIDs for new `DESTINATION`, `HOTEL`, `BOOKING`, and `ItineraryStop` records before synchronization.

## 4. Initial Snapshot Flow (`POST /api/sync/snapshots/` & `GET /api/sync/snapshots/<snapshot_id>/`)
1. Client calls `POST /api/sync/snapshots/` (optional `{"page_size": 100}`).
2. Server opens a PostgreSQL `REPEATABLE READ` transaction (no write locks), captures `snapshot_cursor = OrganizationSyncState.latest_cursor`, and materializes frozen JSON payloads into `SyncSnapshotSession` + `SyncSnapshotItem` (`DESTINATION -> HOTEL -> BOOKING -> REMINDER`, ordered by `sync_id`).
3. Client pages through `GET /api/sync/snapshots/<snapshot_id>/?page=1&page_size=100` until `has_next == false`.
4. Client commits all snapshot items locally, stores `snapshot_cursor`, and transitions to incremental pull from `snapshot_cursor`.

## 5. Incremental Pull Flow (`GET /api/sync/pull/?cursor=<int>&limit=100`)
- Opens PostgreSQL `REPEATABLE READ` transaction (read-only), reads `OrganizationSyncState` high-water mark (`latest_cursor`), and returns committed `SyncChange` rows where `requested_cursor < cursor <= latest_cursor` ordered ascending by `cursor`.
- Returns historical `SyncChange.payload` as stored at commit time (`UPSERT`) or `null` (`DELETE`), never re-serializing live entities.

## 6. Push Mutation Flow (`POST /api/sync/push/`)
- Accepts `{ "client_id": "<optional-uuid>", "mutations": [ ... ] }` (`1..50` mutations, max `1 MB` body).
- Each mutation executes sequentially in its own atomic transaction acquiring canonical lock order:
  `Organization -> OrganizationSyncState -> Booking/Destination/Hotel -> ItineraryStop/BookingReminderRule -> Reminder -> SyncChange/SyncMutationLog`.
- Returns HTTP `200` with per-mutation `results[]` (HTTP `400` if the batch envelope itself is invalid).

## 7. Cursor Semantics
- Invariant: `0 <= min_valid_cursor <= latest_cursor`.
- `cursor` is organization-local (`SyncChange.cursor`), exclusive lower bound (`cursor > requested_cursor`).
- `cursor == 0` is valid when `min_valid_cursor == 0`.
- `cursor < min_valid_cursor` returns `410 Gone` (`SYNC_CURSOR_EXPIRED`).
- `cursor > latest_cursor` returns `400 Bad Request` (`INVALID_CURSOR`).
- Non-empty pull sets `next_cursor` to the last returned event's `cursor`; empty pull sets `next_cursor = requested_cursor`.

## 8. Mutation Envelope
New V2 clients must use `client_mutation_id` (legacy `mutation_id` is retained only as a compatibility alias; supplying both with different values is rejected with `400`):
```json
{
  "client_id": "optional-device-uuid",
  "mutations": [
    {
      "client_mutation_id": "uuid",
      "entity_type": "BOOKING",
      "operation": "UPDATE",
      "entity_sync_id": "uuid",
      "expected_version": 3,
      "payload": {}
    }
  ]
}
```

## 9. Supported Entity–Operation Matrix
| Entity | Supported Operations | Authoritative Service |
|---|---|---|
| `DESTINATION` | `CREATE`, `UPDATE`, `DELETE` | `create_destination`, `update_destination`, `soft_delete_destination` |
| `HOTEL` | `CREATE`, `UPDATE`, `DELETE` | `create_hotel`, `update_hotel`, `soft_delete_hotel` |
| `BOOKING` | `CREATE`, `UPDATE`, `DELETE` | `create_booking`, `update_booking`, `replace_booking_stops`, `soft_delete_booking` |
| `REMINDER` | `ACKNOWLEDGE`, `DISMISS`, `SNOOZE` | `acknowledge_reminder`, `dismiss_reminder`, `snooze_reminder` |

## 10. Expected Version Behavior
- `UPDATE`, `DELETE`, `ACKNOWLEDGE`, `DISMISS`, and `SNOOZE` require `expected_version >= 1`.
- Mismatch raises `SyncConflictError` and returns `status: "CONFLICT"` (`VERSION_CONFLICT`) with `current: {"entity_version", "payload"}` for authorized same-org entities.

## 11. Idempotency Behavior
- `SyncMutationLog` is unique per `(organization, client_mutation_id)` with SHA-256 `request_hash` over `(method, route, entity_type, entity_sync_id, expected_version, payload)`.
- Same user + same hash -> returns cached result with `replayed: true`.
- Same `client_mutation_id` + different hash -> `IDEMPOTENCY_MISMATCH`.
- Same `client_mutation_id` + different user -> `FORBIDDEN` (`IDEMPOTENCY_FORBIDDEN`).

## 12. Mutation Status Vocabulary & 13. Retry Classification
| Status | Persisted in `SyncMutationLog` | Replayable | Auto-Retry Safe | User Action Needed |
|---|---|---|---|---|
| `APPLIED` | Yes (`APPLIED`) | Yes | Yes (same ID) | No |
| `NO_CHANGE` | Yes (`APPLIED`) | Yes | Yes (same ID) | No |
| `CONFLICT` | Yes (`CONFLICT`) | Yes | No | Yes (reconcile) |
| `INVALID` | Yes (`VALIDATION_ERROR`) | Yes | No | Yes (fix input) |
| `FORBIDDEN` | Yes (`FORBIDDEN`) | Yes | No | Yes |
| `NOT_FOUND` | Yes (`VALIDATION_ERROR`) | Yes | No | Yes |
| `IDEMPOTENCY_MISMATCH` | No (rejected) | No | No | Client bug / new ID |
| `ERROR` | No (rolled back) | N/A | Yes (same ID) | Retry / inspect |

## 14. Conflict Handling
Optimistic concurrency only. No last-write-wins or automatic server-side field merging is performed.

## 15. Dependency Ordering
Batch mutations execute sequentially in submitted order. Dependent creates (e.g. `Destination` -> `Hotel` -> `Booking`) must be ordered in the batch; if a prerequisite fails, dependent mutations fail explicitly (`NOT_FOUND`).

## 16. Strict Booking Stop Replacement
- Scalar `BOOKING` `UPDATE` omits `stops` (or sets `replace_stops: false`), preserving existing stops.
- Replacing stops requires `"replace_stops": true` and a non-empty `"stops"` array.
- Supplying `"stops"` without `"replace_stops": true` is rejected (`INVALID`).

## 17. Soft-Delete Tombstones
`BOOKING`, `DESTINATION`, and `HOTEL` deletions set `deleted_at`, increment `version`, and emit `SyncChange(operation="DELETE", payload=null)`. `BOOKING` deletion requires `ADMIN` role.

## 18. Authentication & 19. Organization Isolation
- All `/api/sync/` endpoints require `JWTAuthentication` (`Bearer <access_token>`) and `IsActiveOrganizationMember`.
- `organization` is resolved strictly from `request.user.organization`; client-supplied org IDs are rejected or ignored.
- Snapshot sessions are scoped to `(organization_id, user_id)` (`404` on foreign access).
- Offline push relationships must use `destination_sync_id` and `hotel_sync_id`; integer FKs are rejected.

## 20. Snapshot Expiration & 21. Request Limits
- Snapshot TTL: `30 minutes` (`410 SNAPSHOT_EXPIRED` after expiry).
- Page size (`snapshots` & `pull`): default `100`, min `1`, max `500`.
- Push batch: min `1`, max `50` mutations, max `1 MB` (`1,048,576` bytes) request body.

## 22. Known Limitations
- No automatic `SyncChange` retention pruning or expired snapshot cleanup scheduler is implemented yet.
- Synchronous snapshot materialization builds items in Python memory before `bulk_create(batch_size=500)`.

## 23. Mandatory Future Client Invariants
- New clients must use `client_mutation_id`.
- A `client_mutation_id` is immutable after transmission.
- Identical transport retries reuse the same `client_mutation_id`.
- Changed or corrected mutations must receive a new `client_mutation_id`.
- Client-generated `entity_sync_id` UUIDs remain permanent.
- Never silently overwrite a newer server version or automatically resurrect deleted entities.
- Advance local server cursor only after atomically applying the corresponding pull page locally.
- Apply initial snapshot before pulling from `snapshot_cursor`.
- Submit dependencies in valid order (`Destination -> Hotel -> Booking`).
- Unsent edits may be coalesced only before transmission when semantically safe; already-transmitted mutations must never be rewritten.
- Permanent failures (`CONFLICT`, `INVALID`, `FORBIDDEN`, `NOT_FOUND`) must not be retried indefinitely.
- Unexpected server errors (`ERROR` / `5xx`) may be retried with the same immutable mutation.
- Offline clients must not rely on integer database foreign keys.
- The server remains authoritative.
