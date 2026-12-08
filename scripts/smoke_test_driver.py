"""Exercise delivery proof, failure notes, the two-attempt cap, and return authorization."""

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

        def make_parcel(label: str) -> tuple[dict, str]:
            sender = checked(
                client.post(
                    "/api/v1/customers",
                    json={"name": f"DRIVER-SMOKE-{run_id}-{label}-SENDER"},
                    headers=headers,
                ),
                201,
                "Create sender customer",
            )
            recipient = checked(
                client.post(
                    "/api/v1/customers",
                    json={"name": f"DRIVER-SMOKE-{run_id}-{label}-RECIPIENT"},
                    headers=headers,
                ),
                201,
                "Create recipient customer",
            )
            parcel = checked(
                client.post(
                    "/api/v1/parcels",
                    json={
                        "tracking_number": f"DRIVER-SMOKE-{run_id}-{label}",
                        "sender_id": sender["id"],
                        "recipient_id": recipient["id"],
                        "origin_station_id": args.origin_station,
                        "destination_station_id": args.destination_station,
                    },
                    headers=headers,
                ),
                201,
                "Create parcel",
            )
            for version, next_status in enumerate(
                (
                    "collected",
                    "at_origin_station",
                    "sorted",
                    "in_transit",
                    "at_destination_station",
                ),
                start=1,
            ):
                checked(
                    client.post(
                        f"/api/v1/parcels/{parcel['id']}/transitions",
                        json={
                            "client_event_id": str(uuid4()),
                            "to_status": next_status,
                            "expected_version": version,
                            "station_id": args.origin_station,
                        },
                        headers=headers,
                    ),
                    200,
                    f"Prepare driver parcel: {next_status}",
                )
            return parcel, sender["id"]

        def open_run(parcel: dict) -> dict:
            run = checked(
                client.post(
                    "/api/v1/runs",
                    json={
                        "station_id": args.destination_station,
                        "driver_id": checked(
                            client.get("/api/v1/auth/me", headers=headers),
                            200,
                            "Read admin identity",
                        )["id"],
                    },
                    headers=headers,
                ),
                201,
                "Create delivery run",
            )
            checked(
                client.post(
                    f"/api/v1/runs/{run['id']}/parcels",
                    json={"tracking_number": parcel["tracking_number"], "expected_version": 1},
                    headers=headers,
                ),
                200,
                "Assign parcel to driver",
            )
            checked(
                client.post(
                    f"/api/v1/runs/{run['id']}/dispatch",
                    json={"client_event_id": str(uuid4()), "expected_version": 2},
                    headers=headers,
                ),
                200,
                "Dispatch driver run",
            )
            return run

        delivered_parcel, _ = make_parcel("QR-DELIVERED")
        delivered_run = open_run(delivered_parcel)
        delivered = checked(
            client.post(
                f"/api/v1/runs/{delivered_run['id']}/parcels/{delivered_parcel['id']}/attempt",
                json={
                    "client_event_id": str(uuid4()),
                    "expected_parcel_version": 7,
                    "outcome": "delivered",
                    "proof_qr": f"QR-PROOF-{run_id}-{uuid4().hex}",
                },
                headers=headers,
            ),
            200,
            "Complete delivery with QR proof",
        )
        if delivered["parcel_status"] != "delivered":
            raise SystemExit("QR delivery did not produce delivered status.")

        return_parcel, sender_id = make_parcel("RETURN-AFTER-FAILURE")
        for attempt_number, failure_reason in ((1, "recipient_unavailable"), (2, "other")):
            run = open_run(return_parcel)
            failed = checked(
                client.post(
                    f"/api/v1/runs/{run['id']}/parcels/{return_parcel['id']}/attempt",
                    json={
                        "client_event_id": str(uuid4()),
                        "expected_parcel_version": 7 + (attempt_number - 1) * 2,
                        "outcome": "failed",
                        "failure_reason": failure_reason,
                        "notes": f"Driver smoke-test notes for attempt {attempt_number}",
                    },
                    headers=headers,
                ),
                200,
                f"Record failed delivery attempt {attempt_number}",
            )
            if failed["parcel_status"] != "delivery_failed":
                raise SystemExit("Failed attempt did not produce delivery_failed status.")

        extra_run = checked(
            client.post(
                "/api/v1/runs",
                json={
                    "station_id": args.destination_station,
                    "driver_id": checked(
                        client.get("/api/v1/auth/me", headers=headers), 200, "Read admin identity"
                    )["id"],
                },
                headers=headers,
            ),
            201,
            "Create third delivery run",
        )
        checked(
            client.post(
                f"/api/v1/runs/{extra_run['id']}/parcels",
                json={"tracking_number": return_parcel["tracking_number"], "expected_version": 1},
                headers=headers,
            ),
            200,
            "Add exhausted parcel to third run",
        )
        cap_response = client.post(
            f"/api/v1/runs/{extra_run['id']}/dispatch",
            json={"client_event_id": str(uuid4()), "expected_version": 2},
            headers=headers,
        )
        if cap_response.status_code != 409 or cap_response.json().get("detail") != (
            "delivery_attempt_limit_reached"
        ):
            raise SystemExit("Third delivery attempt was not rejected at the configured limit.")

        checked(
            client.post(
                f"/api/v1/parcels/{return_parcel['id']}/return-authorizations",
                json={"customer_id": sender_id, "client_event_id": str(uuid4())},
                headers=headers,
            ),
            201,
            "Record customer-authorized return",
        )
        returned = checked(
            client.post(
                f"/api/v1/parcels/{return_parcel['id']}/return-dispatch",
                json={"client_event_id": str(uuid4()), "expected_parcel_version": 10},
                headers=headers,
            ),
            200,
            "Dispatch customer-authorized return",
        )
        if returned["status"] != "return_in_transit":
            raise SystemExit("Customer-authorized return did not enter return_in_transit.")

    print("Driver smoke check passed: QR proof, failure notes, two-attempt cap, customer return.")
    print("Smoke-test customers, parcels, runs, attempts, and events remain in the local database.")


if __name__ == "__main__":
    main()
