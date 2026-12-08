from app.models.parcel import ParcelStatus
from app.schemas.parcels import ParcelRead


def test_every_persisted_parcel_status_has_the_documented_canonical_name():
    expected = {
        ParcelStatus.REGISTERED: "BOOKED",
        ParcelStatus.COLLECTED: "COLLECTED",
        ParcelStatus.AT_ORIGIN_STATION: "WAREHOUSE_RECEIVED",
        ParcelStatus.SORTED: "SORTED",
        ParcelStatus.IN_TRANSIT: "DISPATCHED",
        ParcelStatus.AT_DESTINATION_STATION: "AT_DESTINATION_STATION",
        ParcelStatus.READY_FOR_COLLECTION: "READY_FOR_COLLECTION",
        ParcelStatus.COLLECTED_BY_RECIPIENT: "COLLECTED_BY_RECIPIENT",
        ParcelStatus.OUT_FOR_DELIVERY: "OUT_FOR_DELIVERY",
        ParcelStatus.DELIVERED: "DELIVERED",
        ParcelStatus.DELIVERY_FAILED: "DELIVERY_ATTEMPTED",
        ParcelStatus.CANCELLED: "CANCELLED",
        ParcelStatus.RETURN_IN_TRANSIT: "RETURN_IN_TRANSIT",
        ParcelStatus.RETURNED_TO_SENDER: "RETURNED_TO_SENDER",
    }

    assert set(expected) == set(ParcelStatus)
    for persisted_status, canonical_status in expected.items():
        parcel = ParcelRead.model_construct(status=persisted_status)
        assert parcel.canonical_status == canonical_status
