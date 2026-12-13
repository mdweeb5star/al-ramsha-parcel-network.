from fastapi import APIRouter

from app.api.v1 import (
    admin,
    auth,
    driver,
    finance,
    health,
    media,
    network,
    operations,
    parcels,
    support,
    warehouse,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(admin.router)
api_router.include_router(health.public_router)
api_router.include_router(auth.router)
api_router.include_router(parcels.router)
api_router.include_router(warehouse.router)
api_router.include_router(driver.router)
api_router.include_router(network.router)
api_router.include_router(operations.router)
api_router.include_router(media.router)
api_router.include_router(finance.router)
api_router.include_router(support.router)
