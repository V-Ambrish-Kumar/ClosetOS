from fastapi import APIRouter

from app.api.endpoints import auth, items, outfits, laundry

api_router = APIRouter()

api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(items.router, prefix="/items", tags=["items"])
api_router.include_router(outfits.router, prefix="/outfits", tags=["outfits"])
api_router.include_router(laundry.router, prefix="/laundry", tags=["laundry"])
