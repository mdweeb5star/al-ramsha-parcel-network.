from datetime import datetime
from decimal import Decimal, InvalidOperation
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.finance import FinanceConfiguration
from app.models.network import ServiceCity, ServiceZone


def quote_customer_shipping(
    db: Session, origin_zone_id: UUID, destination_zone_id: UUID
) -> dict:
    """Quote an individual shipment using the active approved city/zone table.

    This endpoint does not create a parcel, invoice, payment, or ledger entry.
    """
    origin = db.execute(
        select(ServiceZone, ServiceCity)
        .join(ServiceCity, ServiceCity.id == ServiceZone.city_id)
        .where(
            ServiceZone.id == origin_zone_id,
            ServiceZone.is_active.is_(True),
            ServiceCity.is_active.is_(True),
        )
    ).first()
    destination = db.execute(
        select(ServiceZone, ServiceCity)
        .join(ServiceCity, ServiceCity.id == ServiceZone.city_id)
        .where(
            ServiceZone.id == destination_zone_id,
            ServiceZone.is_active.is_(True),
            ServiceCity.is_active.is_(True),
        )
    ).first()
    if origin is None or destination is None:
        raise HTTPException(404, "active_service_zone_not_found")

    today = datetime.now(ZoneInfo("Africa/Tripoli")).date()
    configuration = db.scalar(
        select(FinanceConfiguration)
        .where(
            FinanceConfiguration.key == "customer_shipping_rates",
            FinanceConfiguration.status == "active",
            or_(
                FinanceConfiguration.effective_from.is_(None),
                FinanceConfiguration.effective_from <= today,
            ),
            or_(
                FinanceConfiguration.effective_to.is_(None),
                FinanceConfiguration.effective_to >= today,
            ),
        )
        .order_by(FinanceConfiguration.version.desc())
    )
    if configuration is None:
        raise HTTPException(409, "active_customer_shipping_rates_required")

    origin_zone, origin_city = origin
    destination_zone, destination_city = destination
    route = (
        origin_city.code,
        origin_zone.code,
        destination_city.code,
        destination_zone.code,
    )
    rates = configuration.value.get("rates") if isinstance(configuration.value, dict) else None
    if not isinstance(rates, list):
        raise HTTPException(409, "invalid_customer_shipping_rate_configuration")
    matched = None
    for rate in rates:
        if not isinstance(rate, dict):
            raise HTTPException(409, "invalid_customer_shipping_rate_configuration")
        candidate = (
            str(rate.get("origin_city_code", "")).strip().upper(),
            str(rate.get("origin_zone_code", "")).strip().upper(),
            str(rate.get("destination_city_code", "")).strip().upper(),
            str(rate.get("destination_zone_code", "")).strip().upper(),
        )
        if candidate == route:
            matched = rate
            break
    if matched is None:
        raise HTTPException(409, "customer_shipping_rate_not_configured_for_route")
    try:
        amount_dinars = Decimal(str(matched["amount_dinars"]))
    except (KeyError, InvalidOperation, TypeError):
        raise HTTPException(409, "invalid_customer_shipping_rate_configuration") from None
    amount_minor = amount_dinars * 1000
    if (
        configuration.value.get("currency") != "LYD"
        or not amount_dinars.is_finite()
        or amount_dinars <= 0
        or amount_dinars.as_tuple().exponent < -3
        or amount_minor != amount_minor.to_integral_value()
        or amount_minor >= 2**63
    ):
        raise HTTPException(409, "invalid_customer_shipping_rate_configuration")
    return {
        "origin_city_code": origin_city.code,
        "origin_zone_code": origin_zone.code,
        "origin_zone_name_en": origin_zone.name_en,
        "origin_zone_name_ar": origin_zone.name_ar,
        "destination_city_code": destination_city.code,
        "destination_zone_code": destination_zone.code,
        "destination_zone_name_en": destination_zone.name_en,
        "destination_zone_name_ar": destination_zone.name_ar,
        "amount_minor": int(amount_minor),
        "currency": "LYD",
        "rate_configuration_version": configuration.version,
    }
