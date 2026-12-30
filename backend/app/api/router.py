from fastapi import APIRouter

from app.api.routes import (
    auth,
    bookkeeping,
    businesses,
    customers,
    expenses,
    health,
    invoices,
    payments,
    vendors,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(businesses.router)
api_router.include_router(customers.router)
api_router.include_router(vendors.router)
api_router.include_router(invoices.router)
api_router.include_router(payments.router)
api_router.include_router(expenses.router)
api_router.include_router(bookkeeping.router)
