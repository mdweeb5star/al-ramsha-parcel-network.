"""Exercise authenticated customer and parcel endpoints against a running API."""

import argparse
from getpass import getpass
from uuid import uuid4

import httpx


def require_status(response: httpx.Response, expected: int, step: str) -> dict:
    if response.status_code != expected:
        raise SystemExit(
            f"{step} failed: expected HTTP {expected}, got {response.status_code}: {response.text}"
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
    prefix = f"API-SMOKE-{uuid4().hex[:10]}"
    with httpx.Client(base_url=args.base_url.rstrip("/"), timeout=15) as client:
        token = require_status(
            client.post(
                "/api/v1/auth/token",
                data={"username": username, "password": password},
            ),
            200,
            "Login",
        )["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        sender = require_status(
            client.post("/api/v1/customers", json={"name": f"{prefix} Sender"}, headers=headers),
            201,
            "Create sender customer",
        )
        recipient = require_status(
            client.post("/api/v1/customers", json={"name": f"{prefix} Recipient"}, headers=headers),
            201,
            "Create recipient customer",
        )
        parcel = require_status(
            client.post(
                "/api/v1/parcels",
                json={
                    "tracking_number": prefix,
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

        rejected = client.post(
            f"/api/v1/parcels/{parcel['id']}/transitions",
            json={
                "client_event_id": str(uuid4()),
                "to_status": "delivered",
                "expected_version": 1,
                "station_id": args.origin_station,
            },
            headers=headers,
        )
        require_status(rejected, 409, "Reject invalid lifecycle transition")

        event_id = str(uuid4())
        collected = require_status(
            client.post(
                f"/api/v1/parcels/{parcel['id']}/transitions",
                json={
                    "client_event_id": event_id,
                    "to_status": "collected",
                    "expected_version": 1,
                    "station_id": args.origin_station,
                },
                headers=headers,
            ),
            200,
            "Record collection",
        )
        if collected["status"] != "collected" or collected["version"] != 2:
            raise SystemExit("Collection response has unexpected status or version.")

        replay = require_status(
            client.post(
                f"/api/v1/parcels/{parcel['id']}/transitions",
                json={
                    "client_event_id": event_id,
                    "to_status": "collected",
                    "expected_version": 1,
                    "station_id": args.origin_station,
                },
                headers=headers,
            ),
            200,
            "Replay collection event idempotently",
        )
        if replay["status"] != "collected" or replay["version"] != 2:
            raise SystemExit("Idempotent replay returned unexpected canonical parcel state.")

        received = require_status(
            client.post(
                f"/api/v1/parcels/{parcel['id']}/transitions",
                json={
                    "client_event_id": str(uuid4()),
                    "to_status": "at_origin_station",
                    "expected_version": 2,
                    "station_id": args.origin_station,
                },
                headers=headers,
            ),
            200,
            "Record origin station receipt",
        )
        if received["status"] != "at_origin_station" or received["version"] != 3:
            raise SystemExit("Receipt response has unexpected status or version.")

        fetched = require_status(
            client.get(f"/api/v1/parcels/{parcel['id']}", headers=headers),
            200,
            "Read parcel",
        )
        if fetched["status"] != "at_origin_station":
            raise SystemExit("Parcel read did not return the latest status.")
        events = require_status(
            client.get(f"/api/v1/parcels/{parcel['id']}/events", headers=headers),
            200,
            "Read parcel event history",
        )
        if [event["to_status"] for event in events] != [
            "registered",
            "collected",
            "at_origin_station",
        ]:
            raise SystemExit("Parcel history did not return the complete ordered status sequence.")
        if events[1]["client_event_id"] != event_id:
            raise SystemExit("Parcel history does not include the original collection event ID.")

    print("API smoke check passed:")
    print(
        "login, customers, parcel, rejected transition, event replay, receipt, "
        "parcel read, and ordered event history"
    )
    print(f"Test tracking number: {prefix}")
    print("Smoke-test customer, parcel, and event records remain in the local database.")


if __name__ == "__main__":
    main()
