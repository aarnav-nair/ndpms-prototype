from fastapi import APIRouter

from app.api.v1 import (
    admin,
    auth,
    clients,
    etfs,
    instruments,
    orders,
    oversight,
    portfolios,
    proposals,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(admin.router)
api_router.include_router(clients.router)
api_router.include_router(instruments.router)
api_router.include_router(etfs.router)
api_router.include_router(portfolios.router)
api_router.include_router(proposals.router)
api_router.include_router(orders.router)
api_router.include_router(oversight.router)
