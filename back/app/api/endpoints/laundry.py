from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional
from app.core.database import get_db
from app.api.endpoints.auth import get_current_user
from app.models.user import User
from app.schemas.laundry import LaundryResponse, LaundryItem, LaundryStatus
from app.crud import laundry as laundry_crud
from app.models.laundry import LaundryStatus as LaundryStatusEnum
import logging

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/", response_model=List[LaundryItem])
async def get_laundry_items(
    status: Optional[LaundryStatus] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get all laundry items for current user"""
    try:
        # Convert schema enum to model enum if needed
        model_status = None
        if status:
            model_status = LaundryStatusEnum(status.value)
        
        items = laundry_crud.get_laundry_items_with_details(
            db=db, 
            owner_id=current_user.id, 
            status=model_status
        )
        return items
    except Exception as e:
        logger.error(f"Error fetching laundry items: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to fetch laundry items")


@router.post("/mark-worn")
async def mark_items_worn(
    item_ids: List[int],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Mark items as worn"""
    try:
        if not item_ids:
            raise HTTPException(status_code=400, detail="No item IDs provided")
        
        # Verify user owns the items
        from app.crud import item as item_crud
        user_items = item_crud.get_items_by_owner(db, current_user.id)
        user_item_ids = [item.id for item in user_items]
        
        # Filter to only include items owned by the user
        valid_item_ids = [item_id for item_id in item_ids if item_id in user_item_ids]
        
        if not valid_item_ids:
            raise HTTPException(status_code=400, detail="No valid items found")
        
        updated_count = laundry_crud.update_items_status(
            db=db,
            item_ids=valid_item_ids,
            in_laundry=True,  # Mark as worn (in laundry)
            user_id=current_user.id
        )
        
        return {
            "message": f"Marked {updated_count} items as worn",
            "updated_count": updated_count
        }
    except Exception as e:
        logger.error(f"Error marking items as worn: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to mark items as worn")


@router.post("/mark-clean")
async def mark_items_clean(
    item_ids: List[int],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Mark items as clean (washed)"""
    try:
        if not item_ids:
            raise HTTPException(status_code=400, detail="No item IDs provided")
        
        # Verify user owns the items
        from app.crud import item as item_crud
        user_items = item_crud.get_items_by_owner(db, current_user.id)
        user_item_ids = [item.id for item in user_items]
        
        # Filter to only include items owned by the user
        valid_item_ids = [item_id for item_id in item_ids if item_id in user_item_ids]
        
        if not valid_item_ids:
            raise HTTPException(status_code=400, detail="No valid items found")
        
        updated_count = laundry_crud.update_items_status(
            db=db,
            item_ids=valid_item_ids,
            in_laundry=False,  # Mark as clean (not in laundry)
            user_id=current_user.id
        )
        
        return {
            "message": f"Marked {updated_count} items as clean",
            "updated_count": updated_count
        }
    except Exception as e:
        logger.error(f"Error marking items as clean: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to mark items as clean")


@router.get("/stats")
async def get_laundry_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get laundry statistics for current user"""
    try:
        stats = laundry_crud.get_laundry_stats(db=db, owner_id=current_user.id)
        return stats
    except Exception as e:
        logger.error(f"Error fetching laundry stats: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to fetch laundry stats")
