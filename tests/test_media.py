import struct
import zlib

import pytest

from app.core.config import get_settings
from app.core.security import hash_password
from app.models import Customer, Parcel, Permission, Role, Station, User


@pytest.fixture
def private_media_root(monkeypatch, tmp_path):
    monkeypatch.setenv("MEDIA_STORAGE_DIR", str(tmp_path / "private-media"))
    get_settings.cache_clear()
    yield tmp_path / "private-media"
    get_settings.cache_clear()


def _png_1x1() -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(kind + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)

    header = struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0)
    pixels = zlib.compress(b"\x00\x00\x00\x00\xff")
    return (
        b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", pixels) + chunk(b"IEND", b"")
    )


def test_parcel_photo_upload_is_private_and_auditable(client, db_session, private_media_root):
    read_permission = Permission(key="parcel.read", description="Read parcels")
    user = User(
        email="media-operator@example.test",
        full_name="Media Operator",
        password_hash=hash_password("correct-password"),
        roles=[
            Role(
                key="media_operator_test",
                name="Media Operator",
                permissions=[
                    read_permission,
                    Permission(key="parcel.media.upload", description="Upload parcel media"),
                ],
            )
        ],
    )
    outsider = User(
        email="media-outsider@example.test",
        full_name="Media Outsider",
        password_hash=hash_password("correct-password"),
        roles=[
            Role(key="media_outsider_test", name="Media Outsider", permissions=[read_permission])
        ],
    )
    origin = Station(code="MEDIA-ORG", name="Media Origin")
    destination = Station(code="MEDIA-DST", name="Media Destination")
    other_station = Station(code="MEDIA-OTHER", name="Other Station")
    outsider.station = other_station
    sender = Customer(name="Media Sender")
    recipient = Customer(name="Media Recipient")
    db_session.add_all([user, outsider, origin, destination, other_station, sender, recipient])
    db_session.flush()
    parcel = Parcel(
        tracking_number="MEDIA-TEST-1",
        sender_id=sender.id,
        recipient_id=recipient.id,
        origin_station_id=origin.id,
        destination_station_id=destination.id,
    )
    db_session.add(parcel)
    db_session.commit()

    def auth_headers(email):
        token = client.post(
            "/api/v1/auth/token",
            data={"username": email, "password": "correct-password"},
        ).json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    headers = auth_headers(user.email)
    media_bytes = _png_1x1()
    upload = client.post(
        f"/api/v1/parcels/{parcel.id}/media",
        headers=headers,
        data={"kind": "damage_evidence", "description": "Corner damage"},
        files={"upload": ("damage.png", media_bytes, "image/png")},
    )
    assert upload.status_code == 201
    metadata = upload.json()
    assert metadata["kind"] == "damage_evidence"
    assert metadata["content_type"] == "image/png"
    assert metadata["byte_size"] == len(media_bytes)
    assert metadata["sha256"]
    stored_files = list(private_media_root.rglob("*.png"))
    assert len(stored_files) == 1
    assert stored_files[0].read_bytes() == media_bytes
    assert client.get(f"/data/private-media/{stored_files[0].name}").status_code == 404

    listed = client.get(f"/api/v1/parcels/{parcel.id}/media", headers=headers)
    assert listed.status_code == 200
    assert [entry["id"] for entry in listed.json()] == [metadata["id"]]
    downloaded = client.get(
        f"/api/v1/parcels/{parcel.id}/media/{metadata['id']}/content", headers=headers
    )
    assert downloaded.status_code == 200
    assert downloaded.content == media_bytes
    assert downloaded.headers["x-content-type-options"] == "nosniff"
    denied = client.get(f"/api/v1/parcels/{parcel.id}/media", headers=auth_headers(outsider.email))
    assert denied.status_code == 404


def test_parcel_media_rejects_non_image_content_and_enforces_size(
    client, db_session, private_media_root, monkeypatch
):
    user = User(
        email="invalid-media-operator@example.test",
        full_name="Invalid Media Operator",
        password_hash=hash_password("correct-password"),
        roles=[
            Role(
                key="invalid_media_operator_test",
                name="Invalid Media Operator",
                permissions=[
                    Permission(key="parcel.media.upload", description="Upload parcel media")
                ],
            )
        ],
    )
    origin = Station(code="BADMEDIA-ORG", name="Bad Media Origin")
    destination = Station(code="BADMEDIA-DST", name="Bad Media Destination")
    sender = Customer(name="Bad Media Sender")
    recipient = Customer(name="Bad Media Recipient")
    db_session.add_all([user, origin, destination, sender, recipient])
    db_session.flush()
    parcel = Parcel(
        tracking_number="MEDIA-TEST-2",
        sender_id=sender.id,
        recipient_id=recipient.id,
        origin_station_id=origin.id,
        destination_station_id=destination.id,
    )
    db_session.add(parcel)
    db_session.commit()
    token = client.post(
        "/api/v1/auth/token",
        data={"username": user.email, "password": "correct-password"},
    ).json()["access_token"]
    response = client.post(
        f"/api/v1/parcels/{parcel.id}/media",
        headers={"Authorization": f"Bearer {token}"},
        data={"kind": "parcel_photo"},
        files={"upload": ("not-image.png", b"not a real image", "image/png")},
    )
    assert response.status_code == 415
    assert not private_media_root.exists()

    monkeypatch.setenv("MEDIA_MAX_BYTES", "8")
    get_settings.cache_clear()
    too_large = client.post(
        f"/api/v1/parcels/{parcel.id}/media",
        headers={"Authorization": f"Bearer {token}"},
        data={"kind": "parcel_photo"},
        files={"upload": ("large.png", _png_1x1(), "image/png")},
    )
    assert too_large.status_code == 413
    assert not private_media_root.exists()
