from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import Dict, Any, List, Optional
from app.core.database import get_db
from app.api.endpoints.auth import get_current_user, get_current_active_user
from app.models.user import User as UserModel
from app.crud import item as item_crud
from app.crud import laundry as laundry_crud
from pydantic import BaseModel
import logging
from app.models.user import User
from app.models.item import Item
from app.models.laundry import Laundry, LaundryStatus
from sqlalchemy.orm import joinedload

logger = logging.getLogger(__name__)

router = APIRouter()

# REST API endpoints for outfits
@router.post("/recommend")
async def recommend_outfit_post(
    weather_data: Optional[Dict[str, Any]] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Recommend an outfit via REST API (POST)"""
    try:
        # Get user's items with laundry status
        items = db.query(Item).options(joinedload(Item.laundry_status)).filter(Item.owner_id == current_user.id).all()
        if not items:
            return {"recommendation": None, "message": "No items found in your wardrobe"}
        
        # Simple recommendation logic
        available_items = [item for item in items if not item.laundry_status or not item.laundry_status.in_laundry]
        tops = [item for item in available_items if item.garment_group == 'Top']
        bottoms = [item for item in available_items if item.garment_group == 'Bottom']
        
        recommendation = None
        if tops and bottoms:
            # Create a simple top-bottom combination
            top = tops[0]
            bottom = bottoms[0]
            recommendation = {
                "top_item": {
                    "id": top.id,
                    "title": top.title,
                    "color": top.color,
                    "image_url": top.image_urls[0] if top.image_urls else None
                },
                "bottom_item": {
                    "id": bottom.id,
                    "title": bottom.title,
                    "color": bottom.color,
                    "image_url": bottom.image_urls[0] if bottom.image_urls else None
                }
            }
        
        return {"recommendation": recommendation, "message": "Outfit recommended successfully"}
        
    except Exception as e:
        logger.error(f"Error recommending outfit: {e}")
        raise HTTPException(status_code=500, detail="Failed to recommend outfit")

@router.get("/recommend")
async def recommend_outfit(
    weather_data: Optional[Dict[str, Any]] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Recommend an outfit via REST API"""
    try:
        # Get user's items with laundry status
        items = db.query(Item).options(joinedload(Item.laundry_status)).filter(Item.owner_id == current_user.id).all()
        if not items:
            return {"recommendation": None, "message": "No items found in your wardrobe"}
        
        # Simple recommendation logic
        available_items = [item for item in items if not item.laundry_status or not item.laundry_status.in_laundry]
        tops = [item for item in available_items if item.garment_group == 'Top']
        bottoms = [item for item in available_items if item.garment_group == 'Bottom']
        
        recommendation = None
        if tops and bottoms:
            # Create a simple top-bottom combination
            top = tops[0]
            bottom = bottoms[0]
            recommendation = {
                "top_item": {
                    "id": top.id,
                    "title": top.title,
                    "color": top.color,
                    "image_url": top.image_urls[0] if top.image_urls else None
                },
                "bottom_item": {
                    "id": bottom.id,
                    "title": bottom.title,
                    "color": bottom.color,
                    "image_url": bottom.image_urls[0] if bottom.image_urls else None
                }
            }
        
        return {"recommendation": recommendation, "message": "Outfit recommended successfully"}
        
    except Exception as e:
        logger.error(f"Error recommending outfit: {e}")
        raise HTTPException(status_code=500, detail="Failed to recommend outfit")

@router.get("/recommendations")
async def get_outfit_recommendations(
    weather_data: Optional[Dict[str, Any]] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Get outfit recommendations via REST API"""
    try:
        # Get user's items
        items = item_crud.get_items_by_owner(db, current_user.id)
        if not items:
            return {"recommendations": [], "message": "No items found in your wardrobe"}
        
        # Simple recommendation logic
        available_items = [item for item in items if not item.in_laundry]
        tops = [item for item in available_items if item.garment_group == 'Top']
        bottoms = [item for item in available_items if item.garment_group == 'Bottom']
        
        recommendations = []
        if tops and bottoms:
            # Create simple top-bottom combinations
            for i, top in enumerate(tops[:3]):
                for j, bottom in enumerate(bottoms[:3]):
                    if i == j:  # Simple matching
                        recommendations.append({
                            "top_item": {
                                "id": top.id,
                                "title": top.title,
                                "color": top.color,
                                "image_url": top.image_urls[0] if top.image_urls else None
                            },
                            "bottom_item": {
                                "id": bottom.id,
                                "title": bottom.title,
                                "color": bottom.color,
                                "image_url": bottom.image_urls[0] if bottom.image_urls else None
                            }
                        })
                        break
        
        return {"recommendations": recommendations}
        
    except Exception as e:
        logger.error(f"Error getting outfit recommendations: {e}")
        raise HTTPException(status_code=500, detail="Failed to get recommendations")
