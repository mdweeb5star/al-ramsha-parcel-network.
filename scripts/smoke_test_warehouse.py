"""Exercise collection, sorting, manifest dispatch, receipt, and variance APIs."""

import argparse
from getpass import getpass
from uuid import uuid4

import httpx


def checked(response: httpx.Response, expected: int, action: str) -> dict:
    if response.status_code != expected:
        raise SystemExit(
            f"{action} failed: expected HTTP {expected}, got {response.status_code}: "
            f"{response.text}"
        )
    return response.json()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--origin-station", required=True)
    parser.add_argument("--destination-station", required=True)
    args = parser.parse_args()

    username = input("Platform admin email: ").strip()
    password = getpass("Platform admin password: ")
    run_id = uuid4().hex[:10].upper()
    with httpx.Client(base_url=args.base_url.rstrip("/"), timeout=20) as client:
        token = checked(
            client.post("/api/v1/auth/token", data={"username": username, "password": password}),
            200,
            "Login",
        )["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        parcels = []
        for label in ("EXPECTED-A", "EXPECTED-B", "UNMANIFESTED-EXTRA"):
            sender = checked(
                client.post(
                    "/api/v1/customers",
                    json={"name": f"WH-SMOKE-{run_id}-{label}-SENDER"},
                    headers=headers,
                ),
                201,
                "Create sender customer",
            )
            recipient = checked(
                client.post(
                    "/api/v1/customers",
                    json={"name": f"WH-SMOKE-{run_id}-{label}-RECIPIENT"},
                    headers=headers,
                ),
                201,
                "Create recipient customer",
            )
            parcels.append(
                checked(
                    client.post(
                        "/api/v1/parcels",
                        json={
                            "tracking_number": f"WH-SMOKE-{run_id}-{label}",
                            "sender_id": sender["id"],
                            "recipient_id": recipient["id"],
                            "origin_station_id": args.origin_station,
                            "destination_station_id": args.destination_station,
                        },
                        headers=headers,
                    ),
                    201,
                    "Register parcel",
                )
            )

        batch = checked(
            client.post(
                "/api/v1/warehouse/collection-batches",
                json={"station_id": args.origin_station},
                headers=headers,
            ),
            201,
            "Open collection batch",
        )
        for parcel in parcels:
            event_id = str(uuid4())
            scan_body = {
                "tracking_number": parcel["tracking_number"],
                "client_event_id": event_id,
                "expected_version": 1,
            }
            collected = checked(
                client.post(
                    f"/api/v1/warehouse/collection-batches/{batch['id']}/scans",
                    json=scan_body,
                    headers=headers,
                ),
                200,
                "Collect parcel",
            )
            if collected["status"] != "collected":
                raise SystemExit("Collection scan returned an unexpected parcel status.")
            checked(
                client.post(
                    f"/api/v1/warehouse/collection-batches/{batch['id']}/scans",
                    json=scan_body,
                    headers=headers,
                ),
                200,
                "Replay collection scan idempotently",
            )
        checked(
            client.post(
                f"/api/v1/warehouse/collection-batches/{batch['id']}/close", headers=headers
            ),
            200,
            "Close collection batch",
        )

        for parcel in parcels:
            checked(
                client.post(
                    "/api/v1/warehouse/local-receipts",
                    json={
                        "tracking_number": parcel["tracking_number"],
                        "client_event_id": str(uuid4()),
                        "expected_version": 2,
                    },
                    headers=headers,
                ),
                200,
                "Receive parcel at origin station",
            )
            checked(
                client.post(
                    "/api/v1/warehouse/sort-scans",
                    json={
                        "tracking_number": parcel["tracking_number"],
                        "client_event_id": str(uuid4()),
                        "expected_version": 3,
                        "lane": "smoke-test",
                    },
                    headers=headers,
                ),
                200,
                "Sort parcel",
            )

        manifest = checked(
            client.post(
                "/api/v1/warehouse/manifests",
                json={
                    "source_station_id": args.origin_station,
                    "destination_station_id": args.destination_station,
                },
                headers=headers,
            ),
            201,
            "Create outbound manifest",
        )
        for manifest_version, parcel in enumerate(parcels[:2], start=1):
            checked(
                client.post(
                    f"/api/v1/warehouse/manifests/{manifest['id']}/parcels",
                    json={
                        "tracking_number": parcel["tracking_number"],
                        "expected_version": manifest_version,
                    },
                    headers=headers,
                ),
                200,
                "Add parcel to manifest",
            )
        checked(
            client.post(
                f"/api/v1/warehouse/manifests/{manifest['id']}/dispatch",
                json={"client_event_id": str(uuid4()), "expected_version": 3},
                headers=headers,
            ),
            200,
            "Dispatch manifest",
        )

        extra = checked(
            client.post(
                f"/api/v1/parcels/{parcels[2]['id']}/transitions",
                json={
                    "client_event_id": str(uuid4()),
                    "to_status": "in_transit",
                    "expected_version": 4,
                    "station_id": args.origin_station,
                },
                headers=headers,
            ),
            200,
            "Set up unmanifested inbound parcel",
        )

        receipt_event = str(uuid4())
        receipt_body = {
            "tracking_number": parcels[0]["tracking_number"],
            "client_event_id": receipt_event,
            "expected_manifest_version": 4,
            "expected_parcel_version": 5,
        }
        checked(
            client.post(
                f"/api/v1/warehouse/manifests/{manifest['id']}/receipts",
                json=receipt_body,
                headers=headers,
            ),
            200,
            "Receive expected manifest parcel",
        )
        checked(
            client.post(
                f"/api/v1/warehouse/manifests/{manifest['id']}/receipts",
                json=receipt_body,
                headers=headers,
            ),
            200,
            "Replay receipt idempotently",
        )
        parcel_events = checked(
            client.get(f"/api/v1/parcels/{parcels[0]['id']}/events", headers=headers),
            200,
            "Read parcel event history",
        )
        linked_manifest_events = [
            event for event in parcel_events if event["manifest_id"] == manifest["id"]
        ]
        if {event["to_status"] for event in linked_manifest_events} != {
            "in_transit",
            "at_destination_station",
        }:
            raise SystemExit(
                "Parcel event history did not retain manifest dispatch and receipt links."
            )
        checked(
            client.post(
                f"/api/v1/warehouse/manifests/{manifest['id']}/receipts",
                json={
                    "tracking_number": extra["tracking_number"],
                    "client_event_id": str(uuid4()),
                    "expected_manifest_version": 5,
                    "expected_parcel_version": 5,
                    "condition": "damaged",
                },
                headers=headers,
            ),
            200,
            "Record damaged extra parcel",
        )
        checked(
            client.post(
                f"/api/v1/warehouse/manifests/{manifest['id']}/close-receipt",
                json={"expected_version": 6},
                headers=headers,
            ),
            200,
            "Close destination receipt",
        )
        summary = checked(
            client.get(f"/api/v1/warehouse/manifests/{manifest['id']}", headers=headers),
            200,
            "Read manifest variance summary",
        )
        expected_summary = {
            "status": "received",
            "missing_tracking_numbers": [parcels[1]["tracking_number"]],
            "extra_tracking_numbers": [parcels[2]["tracking_number"]],
            "damaged_tracking_numbers": [parcels[2]["tracking_number"]],
        }
        for key, expected in expected_summary.items():
            if summary[key] != expected:
                raise SystemExit(f"Manifest summary {key} mismatch: {summary[key]!r}")

    print(
        "Warehouse smoke check passed: collection, sort, dispatch, receipt, replay, and variance."
    )
    print(f"Manifest code: {manifest['code']}")
    print(
        "Smoke-test customers, parcels, scans, manifest, and events remain in the local database."
    )


if __name__ == "__main__":
    main()
