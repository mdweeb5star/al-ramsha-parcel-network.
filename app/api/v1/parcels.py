from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.csv_export import csv_response
from app.core.permissions import require_permission
from app.db.session import get_db
from app.models.identity import User
from app.models.network import merchant_customer_links, merchant_users
from app.models.parcel import Customer, Parcel, ParcelEvent
from app.schemas.auth import CustomerParcelPage, CustomerParcelSummary
from app.schemas.operations import RecipientPickupQRRead
from app.schemas.parcels import (
    CustomerCreate,
    CustomerRead,
    CustomerShippingQuoteRead,
    CustomerShippingQuoteRequest,
    MerchantBulkParcelCreate,
    MerchantBulkParcelRead,
    MerchantParcelListItem,
    MerchantParcelListRead,
    ParcelCreate,
    ParcelEventRead,
    ParcelLabelRead,
    ParcelRead,
    ParcelTransition,
    PublicTrackingEventRead,
    PublicTrackingRead,
)
from app.services.operations import issue_recipient_pickup_qr
from app.services.parcels import create_parcel, ensure_station_scope, transition_parcel
from app.services.pricing import quote_customer_shipping

router = APIRouter(tags=["customers", "parcels"])


@router.post(
    "/customers/me/shipping-quotes",
    response_model=CustomerShippingQuoteRead,
    tags=["customers"],
    summary="Quote an individual parcel route from the active city/zone rate table",
)
def create_customer_shipping_quote(
    payload: CustomerShippingQuoteRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("customer.self.read")),
):
    if user.customer_id is None:
        raise HTTPException(status_code=403, detail="customer_account_not_linked")
    return quote_customer_shipping(db, payload.origin_zone_id, payload.destination_zone_id)


@router.get("/customers/me/parcels", response_model=CustomerParcelPage, tags=["customers"])
def list_my_customer_parcels(
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("customer.self.read")),
):
    if user.customer_id is None:
        raise HTTPException(status_code=403, detail="customer_account_not_linked")
    base_query = select(Parcel).where(
        (Parcel.sender_id == user.customer_id) | (Parcel.recipient_id == user.customer_id)
    )
    total = db.scalar(select(func.count()).select_from(base_query.subquery())) or 0
    parcels = db.scalars(
        base_query.order_by(Parcel.created_at.desc(), Parcel.id).offset(offset).limit(limit)
    )
    return CustomerParcelPage(
        items=[
            CustomerParcelSummary(
                tracking_number=parcel.tracking_number,
                current_status=str(parcel.status),
                created_at=parcel.created_at,
                updated_at=parcel.updated_at,
            )
            for parcel in parcels
        ],
        total=total,
        offset=offset,
        limit=limit,
    )


@router.get(
    "/merchants/{merchant_id}/parcels",
    response_model=MerchantParcelListRead,
    tags=["merchants"],
)
def list_merchant_parcels(
    merchant_id: UUID,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("parcel.read")),
):
    """List a merchant's shipments without exposing customer contact details."""
    from app.models.network import Merchant

    permission_keys = {p.key for role in user.roles for p in role.permissions}
    is_member = db.execute(
        select(merchant_users.c.user_id).where(
            merchant_users.c.merchant_id == merchant_id,
            merchant_users.c.user_id == user.id,
        )
    ).first()
    if db.get(Merchant, merchant_id) is None or (
        "merchant.manage" not in permission_keys and is_member is None
    ):
        raise HTTPException(status_code=404, detail="merchant_not_found")

    base_query = select(Parcel).where(Parcel.merchant_id == merchant_id)
    total = db.scalar(select(func.count()).select_from(base_query.subquery())) or 0
    parcels = db.scalars(
        base_query.order_by(Parcel.created_at.desc(), Parcel.id).offset(offset).limit(limit)
    )
    canonical_statuses = {
        "registered": "BOOKED",
        "collected": "COLLECTED",
        "at_origin_station": "WAREHOUSE_RECEIVED",
        "sorted": "SORTED",
        "in_transit": "DISPATCHED",
        "at_destination_station": "AT_DESTINATION_STATION",
        "ready_for_collection": "READY_FOR_COLLECTION",
        "collected_by_recipient": "COLLECTED_BY_RECIPIENT",
        "out_for_delivery": "OUT_FOR_DELIVERY",
        "delivered": "DELIVERED",
        "delivery_failed": "DELIVERY_ATTEMPTED",
        "cancelled": "CANCELLED",
        "return_in_transit": "RETURN_IN_TRANSIT",
        "returned_to_sender": "RETURNED_TO_SENDER",
    }
    return MerchantParcelListRead(
        items=[
            MerchantParcelListItem(
                id=parcel.id,
                tracking_number=parcel.tracking_number,
                canonical_status=canonical_statuses.get(str(parcel.status), str(parcel.status)),
                version=parcel.version,
                created_at=parcel.created_at,
            )
            for parcel in parcels
        ],
        total=total,
        offset=offset,
        limit=limit,
    )


@router.get(
    "/merchants/{merchant_id}/parcels/export.csv",
    response_class=Response,
    tags=["merchants"],
    summary="Export a merchant's shipment references as CSV",
)
def export_merchant_parcels_csv(
    merchant_id: UUID,
    limit: int = Query(default=2000, ge=1, le=2000),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("parcel.read")),
):
    """Export shipment references only; customer names and contact details are excluded."""
    from app.models.network import Merchant

    permission_keys = {p.key for role in user.roles for p in role.permissions}
    is_member = db.execute(
        select(merchant_users.c.user_id).where(
            merchant_users.c.merchant_id == merchant_id,
            merchant_users.c.user_id == user.id,
        )
    ).first()
    if db.get(Merchant, merchant_id) is None or (
        "merchant.manage" not in permission_keys and is_member is None
    ):
        raise HTTPException(status_code=404, detail="merchant_not_found")

    parcels = db.scalars(
        select(Parcel)
        .where(Parcel.merchant_id == merchant_id)
        .order_by(Parcel.created_at.desc(), Parcel.id)
        .offset(offset)
        .limit(limit)
    )
    rows = (
        [parcel.tracking_number, str(parcel.status), parcel.version, parcel.created_at.isoformat()]
        for parcel in parcels
    )
    return csv_response(
        f"al-ramsha-merchant-{merchant_id}-shipments.csv",
        ["tracking_number", "status", "version", "created_at"],
        rows,
    )


@router.get("/public/tracking/{tracking_number}", response_model=PublicTrackingRead)
def public_tracking(
    tracking_number: str,
    db: Session = Depends(get_db),
):
    """Expose only parcel status history; never return customer details or free-text notes."""
    parcel = db.scalar(select(Parcel).where(Parcel.tracking_number == tracking_number))
    if parcel is None:
        raise HTTPException(status_code=404, detail="tracking_number_not_found")
    events = db.scalars(
        select(ParcelEvent)
        .where(ParcelEvent.parcel_id == parcel.id)
        .order_by(ParcelEvent.recorded_at, ParcelEvent.id)
    )
    return PublicTrackingRead(
        tracking_number=parcel.tracking_number,
        current_status=parcel.status,
        events=[
            PublicTrackingEventRead(status=event.to_status, recorded_at=event.recorded_at)
            for event in events
        ],
    )


@router.post("/customers", response_model=CustomerRead, status_code=status.HTTP_201_CREATED)
def create_customer(
    payload: CustomerCreate,
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("customer.create")),
):
    customer = Customer(**payload.model_dump())
    db.add(customer)
    db.commit()
    db.refresh(customer)
    return customer


@router.get("/customers", response_model=list[CustomerRead])
def list_customers(
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("customer.read")),
):
    permission_keys = {permission.key for role in user.roles for permission in role.permissions}
    query = select(Customer)
    if "merchant.manage" not in permission_keys:
        query = (
            query.join(
                merchant_customer_links,
                merchant_customer_links.c.customer_id == Customer.id,
            )
            .join(
                merchant_users,
                merchant_users.c.merchant_id == merchant_customer_links.c.merchant_id,
            )
            .where(merchant_users.c.user_id == user.id)
            .distinct()
        )
    return list(
        db.scalars(query.order_by(Customer.created_at).offset(offset).limit(limit))
    )


@router.post("/parcels", response_model=ParcelRead, status_code=status.HTTP_201_CREATED)
def register_parcel(
    payload: ParcelCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("parcel.create")),
):
    try:
        return create_parcel(db, user, payload)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="tracking_number_conflict") from None


@router.post(
    "/merchants/{merchant_id}/parcels/bulk",
    response_model=MerchantBulkParcelRead,
    status_code=status.HTTP_201_CREATED,
)
def register_merchant_parcels_bulk(
    merchant_id: UUID,
    payload: MerchantBulkParcelCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("parcel.create")),
):
    """Register a bounded all-or-nothing group of parcels for one merchant."""
    from app.models.network import Merchant

    merchant = db.get(Merchant, merchant_id)
    if merchant is None:
        raise HTTPException(status_code=404, detail="merchant_not_found")
    permission_keys = {p.key for role in user.roles for p in role.permissions}
    is_member = db.execute(
        select(merchant_users.c.user_id).where(
            merchant_users.c.merchant_id == merchant_id,
            merchant_users.c.user_id == user.id,
        )
    ).first()
    if "merchant.manage" not in permission_keys and is_member is None:
        raise HTTPException(status_code=404, detail="merchant_not_found")

    created = []
    try:
        for parcel_payload in payload.parcels:
            if parcel_payload.merchant_id not in (None, merchant_id):
                raise HTTPException(status_code=422, detail="bulk_merchant_mismatch")
            created.append(
                create_parcel(
                    db,
                    user,
                    parcel_payload.model_copy(update={"merchant_id": merchant_id}),
                    commit=False,
                )
            )
        db.commit()
        for parcel in created:
            db.refresh(parcel)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="bulk_parcel_conflict") from None
    except Exception:
        db.rollback()
        raise
    return MerchantBulkParcelRead(count=len(created), parcels=created)


@router.get("/parcels/{parcel_id}", response_model=ParcelRead)
def read_parcel(
    parcel_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("parcel.read")),
):
    parcel = db.get(Parcel, parcel_id)
    if parcel is None:
        raise HTTPException(status_code=404, detail="parcel_not_found")
    keys = {p.key for role in user.roles for p in role.permissions}
    if parcel.merchant_id is not None and "merchant.manage" not in keys:
        member = db.execute(
            select(merchant_users.c.user_id).where(
                merchant_users.c.merchant_id == parcel.merchant_id,
                merchant_users.c.user_id == user.id,
            )
        ).first()
        if member is None:
            raise HTTPException(status_code=404, detail="parcel_not_found")
    ensure_station_scope(user, (parcel.origin_station_id, parcel.destination_station_id))
    return parcel


@router.get("/parcels/{parcel_id}/events", response_model=list[ParcelEventRead])
def read_parcel_events(
    parcel_id: UUID,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("parcel.read")),
):
    parcel = db.get(Parcel, parcel_id)
    if parcel is None:
        raise HTTPException(status_code=404, detail="parcel_not_found")
    keys = {p.key for role in user.roles for p in role.permissions}
    if parcel.merchant_id is not None and "merchant.manage" not in keys:
        member = db.execute(
            select(merchant_users.c.user_id).where(
                merchant_users.c.merchant_id == parcel.merchant_id,
                merchant_users.c.user_id == user.id,
            )
        ).first()
        if member is None:
            raise HTTPException(status_code=404, detail="parcel_not_found")
    ensure_station_scope(user, (parcel.origin_station_id, parcel.destination_station_id))
    return list(
        db.scalars(
            select(ParcelEvent)
            .where(ParcelEvent.parcel_id == parcel.id)
            .order_by(ParcelEvent.recorded_at, ParcelEvent.id)
            .offset(offset)
            .limit(limit)
        )
    )


@router.get("/parcels/{parcel_id}/label", response_model=ParcelLabelRead)
def read_parcel_label(
    parcel_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("parcel.read")),
):
    parcel = db.get(Parcel, parcel_id)
    if parcel is None:
        raise HTTPException(status_code=404, detail="parcel_not_found")
    keys = {p.key for role in user.roles for p in role.permissions}
    if parcel.merchant_id is not None and "merchant.manage" not in keys:
        member = db.execute(
            select(merchant_users.c.user_id).where(
                merchant_users.c.merchant_id == parcel.merchant_id,
                merchant_users.c.user_id == user.id,
            )
        ).first()
        if member is None:
            raise HTTPException(status_code=404, detail="parcel_not_found")
    ensure_station_scope(user, (parcel.origin_station_id, parcel.destination_station_id))
    if parcel.label is None:
        raise HTTPException(status_code=404, detail="parcel_label_not_found")
    return ParcelLabelRead(
        tracking_number=parcel.tracking_number,
        barcode_value=parcel.label.barcode_value,
        qr_payload=parcel.label.qr_payload,
        created_at=parcel.label.created_at,
    )


@router.post("/parcels/{parcel_id}/pickup-qr", response_model=RecipientPickupQRRead)
def create_recipient_pickup_qr(
    parcel_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return issue_recipient_pickup_qr(db, user, parcel_id)


@router.post("/parcels/{parcel_id}/transitions", response_model=ParcelRead)
def post_transition(
    parcel_id: UUID,
    payload: ParcelTransition,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("parcel.transition")),
):
    parcel = db.get(Parcel, parcel_id)
    if parcel is None:
        raise HTTPException(status_code=404, detail="parcel_not_found")
    return transition_parcel(db, user, parcel, payload)
