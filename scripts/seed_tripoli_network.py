"""Idempotently seed the owner-provided Tripoli city and service zones."""

from __future__ import annotations

import json

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.network import ServiceCity, ServiceZone

ZONES = (
    ("T01", "Central Tripoli", "وسط طرابلس"),
    ("T02", "Souq Al-Jumaa", "سوق الجمعة"),
    ("T03", "Tajoura", "تاجوراء"),
    ("T04", "Ain Zara", "عين زارة"),
    ("T05", "Abu Salim", "أبو سليم"),
    ("T06", "Gargaresh", "قرقارش"),
    ("T07", "Janzour", "جنزور"),
    ("T08", "Al-Sarraj", "السراج"),
)


def seed() -> dict[str, object]:
    with SessionLocal.begin() as db:
        city = db.scalar(select(ServiceCity).where(ServiceCity.code == "TRIPOLI"))
        if city is None:
            city = ServiceCity(code="TRIPOLI", name_en="Tripoli", name_ar="طرابلس")
            db.add(city)
            db.flush()
        elif (city.name_en, city.name_ar) != ("Tripoli", "طرابلس"):
            raise RuntimeError("TRIPOLI already exists with different names; review it manually")

        rows: list[ServiceZone] = []
        for code, name_en, name_ar in ZONES:
            zone = db.scalar(
                select(ServiceZone).where(
                    ServiceZone.city_id == city.id,
                    ServiceZone.code == code,
                )
            )
            if zone is None:
                zone = ServiceZone(
                    city_id=city.id,
                    code=code,
                    name_en=name_en,
                    name_ar=name_ar,
                    is_active=True,
                )
                db.add(zone)
            elif (zone.name_en, zone.name_ar) != (name_en, name_ar):
                raise RuntimeError(
                    f"{code} already exists with different names; review it manually"
                )
            rows.append(zone)
        db.flush()
        return {
            "city": {
                "code": city.code,
                "name_en": city.name_en,
                "name_ar": city.name_ar,
                "id": str(city.id),
            },
            "zones": [
                {
                    "code": zone.code,
                    "name_en": zone.name_en,
                    "name_ar": zone.name_ar,
                    "is_active": zone.is_active,
                }
                for zone in rows
            ],
        }


if __name__ == "__main__":
    print(json.dumps(seed(), ensure_ascii=True, indent=2))
