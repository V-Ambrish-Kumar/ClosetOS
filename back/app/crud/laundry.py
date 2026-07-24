from sqlalchemy.orm import Session
from sqlalchemy import and_, or_
from app.models.laundry import Laundry
from app.models.item import Item
from app.schemas.laundry import LaundryCreate, LaundryUpdate, LaundryItem
from typing import List, Optional
from datetime import datetime


def get_laundry_items(db: Session, skip: int = 0, limit: int = 100, owner_id: Optional[int] = None):
    """Get laundry items with optional owner filter"""
    query = db.query(Laundry).join(Item)
    
    if owner_id is not None:
        query = query.filter(Item.owner_id == owner_id)
    
    return query.offset(skip).limit(limit).all()


def get_dirty_laundry_items(db: Session, owner_id: int):
    """Get items that are currently in laundry (dirty items)"""
    query = db.query(Laundry).join(Item).filter(
        and_(Item.owner_id == owner_id, Laundry.in_laundry == True)
    )
    return query.all()


def get_laundry_by_item_id(db: Session, item_id: int):
    """Get laundry entry by item ID"""
    return db.query(Laundry).filter(Laundry.item_id == item_id).first()


def create_laundry_entry(db: Session, laundry: LaundryCreate):
    """Create a new laundry entry"""
    db_laundry = Laundry(
        user_id=laundry.user_id,
        item_id=laundry.item_id,
        wear_count=laundry.wear_count,
        in_laundry=laundry.in_laundry,
        wear_date=laundry.wear_date,
        wash_date=laundry.wash_date,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    db.add(db_laundry)
    db.commit()
    db.refresh(db_laundry)
    return db_laundry


def update_laundry_item(db: Session, laundry_id: int, laundry_update: LaundryUpdate):
    """Update a laundry item"""
    db_laundry = db.query(Laundry).filter(Laundry.id == laundry_id).first()
    
    if db_laundry:
        update_data = laundry_update.model_dump(exclude_unset=True)
        update_data["updated_at"] = datetime.utcnow()
        
        for key, value in update_data.items():
            setattr(db_laundry, key, value)
        
        db.commit()
        db.refresh(db_laundry)
    
    return db_laundry


def update_items_status(db: Session, item_ids: List[int], in_laundry: bool, user_id: int = None):
    """Update multiple items to a specific laundry status"""
    updated_count = 0
    
    for item_id in item_ids:
        # Check if laundry entry exists
        existing = get_laundry_by_item_id(db, item_id)
        
        if existing:
            # Update existing entry
            existing.in_laundry = in_laundry
            existing.updated_at = datetime.utcnow()
            if in_laundry:
                existing.wear_date = datetime.utcnow()
        else:
            # Create new laundry entry
            # Get user_id from the item if not provided
            if user_id is None:
                item = db.query(Item).filter(Item.id == item_id).first()
                if item:
                    user_id = item.owner_id
                else:
                    continue  # Skip if item doesn't exist
            
            db_laundry = Laundry(
                user_id=user_id,
                item_id=item_id,
                in_laundry=in_laundry,
                wear_date=datetime.utcnow() if in_laundry else None,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )
            db.add(db_laundry)
        
        updated_count += 1
    
    db.commit()
    return updated_count


def get_laundry_stats(db: Session, owner_id: Optional[int] = None):
    """Get laundry statistics"""
    query = db.query(Laundry).join(Item)
    
    if owner_id is not None:
        query = query.filter(Item.owner_id == owner_id)
    
    total_items = query.count()
    clean_items = query.filter(Laundry.in_laundry == False).count()
    worn_items = query.filter(Laundry.in_laundry == True).count()
    
    return {
        "total_items": total_items,
        "clean_items": clean_items,
        "worn_items": worn_items
    }


def get_laundry_items_with_details(db: Session, owner_id: Optional[int] = None, status: Optional[str] = None):
    """Get laundry items with full item details"""
    query = db.query(Laundry).join(Item)
    
    if owner_id is not None:
        query = query.filter(Item.owner_id == owner_id)
    
    # Filter by status if provided
    if status is not None:
        if status.lower() == 'clean':
            query = query.filter(Laundry.in_laundry == False)
        elif status.lower() == 'dirty' or status.lower() == 'worn':
            query = query.filter(Laundry.in_laundry == True)
    
    results = query.all()
    
    laundry_items = []
    for laundry_entry in results:
        # Get first image URL if available
        image_url = '/uploads/default.jpg'
        if laundry_entry.item.images:
            image_url = laundry_entry.item.images[0].url
        
        laundry_items.append({
            "id": laundry_entry.item.id,
            "title": laundry_entry.item.title,
            "category": laundry_entry.item.category,
            "color": getattr(laundry_entry.item, 'color', ''),
            "material": getattr(laundry_entry.item, 'material', ''),
            "pattern": getattr(laundry_entry.item, 'pattern', ''),
            "formality": getattr(laundry_entry.item, 'formality', ''),
            "garment_group": getattr(laundry_entry.item, 'garment_group', ''),
            "image_url": image_url,
            "wear_count": laundry_entry.wear_count,
            "in_laundry": laundry_entry.in_laundry,
            "status": "worn" if laundry_entry.in_laundry else "clean",
            "wear_date": laundry_entry.wear_date,
            "wash_date": laundry_entry.wash_date
        })
    
    return laundry_items


def add_to_laundry(db: Session, user_id: int, item_id: int, wear_date: datetime = None):
    """Add or update a laundry entry when an item is worn"""
    # Check if laundry entry already exists
    existing_entry = db.query(Laundry).filter(Laundry.item_id == item_id).first()
    
    if existing_entry:
        # Update existing entry
        existing_entry.wear_count += 1
        existing_entry.in_laundry = True
        existing_entry.wear_date = wear_date or datetime.utcnow()
        existing_entry.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(existing_entry)
        return existing_entry
    else:
        # Create new entry
        laundry_data = LaundryCreate(
            user_id=user_id,
            item_id=item_id,
            wear_count=1,
            in_laundry=True,
            wear_date=wear_date or datetime.utcnow()
        )
        return create_laundry_entry(db, laundry_data)
