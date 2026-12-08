from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.permissions import require_permission
from app.db.session import get_db
from app.models.identity import User
from app.schemas.driver import (
    DeliveryActionResult,
    DeliveryAttemptComplete,
    DeliveryRunAddParcel,
    DeliveryRunCreate,
    DeliveryRunDetailRead,
    DeliveryRunDispatch,
    DeliveryRunRead,
    DriverHomeRead,
    DriverParcelIntakeCreate,
    DriverParcelIntakeRead,
    DriverParcelRead,
    DriverShiftEnd,
    DriverShiftRead,
    DriverShiftStart,
    ReturnAuthorizationCreate,
    ReturnAuthorizationRead,
    ReturnDispatch,
)
from app.schemas.network import StationRead
from app.schemas.parcels import ParcelRead
from app.services.driver import (
    add_delivery_run_parcel,
    complete_delivery_attempt,
    create_delivery_run,
    dispatch_customer_return,
    dispatch_delivery_run,
    end_driver_shift,
    list_driver_intake_stations,
    list_driver_runs,
    lookup_driver_parcel,
    read_active_driver_shift,
    read_delivery_run,
    read_driver_home,
    record_return_authorization,
    register_driver_parcel,
    start_driver_shift,
)

router = APIRouter(tags=["driver operations", "customer returns"])


@router.get("/drivers/me/intake-stations", response_model=list[StationRead])
def get_driver_intake_stations(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("delivery.operate")),
):
    return list_driver_intake_stations(db, user)


@router.post(
    "/drivers/me/parcels",
    response_model=DriverParcelIntakeRead,
    status_code=status.HTTP_201_CREATED,
)
def create_driver_parcel(
    payload: DriverParcelIntakeCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("delivery.operate")),
):
    try:
        return register_driver_parcel(db, user, payload)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="tracking_number_conflict") from None


@router.get("/drivers/me", response_model=DriverHomeRead)
def read_driver_dashboard(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("delivery.operate")),
):
    return read_driver_home(db, user)


@router.get("/drivers/me/shifts/active", response_model=DriverShiftRead | None)
def get_active_driver_shift(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("delivery.operate")),
):
    return read_active_driver_shift(db, user)


@router.post(
    "/drivers/me/shifts",
    response_model=DriverShiftRead,
    status_code=status.HTTP_201_CREATED,
)
def begin_driver_shift(
    payload: DriverShiftStart,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("delivery.operate")),
):
    return start_driver_shift(db, user, payload)


@router.post("/drivers/me/shifts/{shift_id}/end", response_model=DriverShiftRead)
def finish_driver_shift(
    shift_id: UUID,
    payload: DriverShiftEnd,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("delivery.operate")),
):
    return end_driver_shift(db, user, shift_id, payload)


@router.get("/drivers/me/parcels/{tracking_number}", response_model=DriverParcelRead)
def read_driver_parcel_by_tracking(
    tracking_number: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("delivery.operate")),
):
    return lookup_driver_parcel(db, user, tracking_number)


@router.get("/runs", response_model=list[DeliveryRunRead])
def list_assigned_delivery_runs(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("delivery.operate")),
):
    return list_driver_runs(db, user)


@router.get("/runs/{run_id}", response_model=DeliveryRunDetailRead)
def read_assigned_delivery_run(
    run_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("delivery.operate")),
):
    return read_delivery_run(db, user, run_id)


@router.post("/runs", response_model=DeliveryRunRead, status_code=status.HTTP_201_CREATED)
def open_delivery_run(
    payload: DeliveryRunCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("delivery.manage")),
):
    return create_delivery_run(db, user, payload)


@router.post("/runs/{run_id}/parcels", response_model=DeliveryRunRead)
def add_parcel_to_delivery_run(
    run_id: UUID,
    payload: DeliveryRunAddParcel,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("delivery.manage")),
):
    return add_delivery_run_parcel(db, user, run_id, payload)


@router.post("/runs/{run_id}/dispatch", response_model=DeliveryRunRead)
def dispatch_driver_run(
    run_id: UUID,
    payload: DeliveryRunDispatch,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("delivery.manage")),
):
    return dispatch_delivery_run(db, user, run_id, payload)


@router.post(
    "/runs/{run_id}/parcels/{parcel_id}/attempt",
    response_model=DeliveryActionResult,
)
def complete_driver_attempt(
    run_id: UUID,
    parcel_id: UUID,
    payload: DeliveryAttemptComplete,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("delivery.operate")),
):
    return complete_delivery_attempt(db, user, run_id, parcel_id, payload)


@router.post(
    "/parcels/{parcel_id}/return-authorizations",
    response_model=ReturnAuthorizationRead,
    status_code=status.HTTP_201_CREATED,
)
def authorize_parcel_return(
    parcel_id: UUID,
    payload: ReturnAuthorizationCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("return.record")),
):
    return record_return_authorization(db, user, parcel_id, payload)


@router.post("/parcels/{parcel_id}/return-dispatch", response_model=ParcelRead)
def dispatch_parcel_return(
    parcel_id: UUID,
    payload: ReturnDispatch,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("return.dispatch")),
):
    return dispatch_customer_return(db, user, parcel_id, payload)
