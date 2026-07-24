from sqlalchemy.orm import Session
from sqlalchemy import and_, or_
from app.models.item import Item
from app.schemas.item import ItemCreate
from app.core.vector_db import vector_db
from app.core.analyzer import analyzer
from typing import List


def get_item(db: Session, item_id: int, user_id: int = None):
    """Get item by ID, optionally filtering by user ownership"""
    query = db.query(Item).filter(Item.id == item_id)
    if user_id is not None:
        query = query.filter(Item.owner_id == user_id)
    return query.first()




def get_items_by_owner(
    db: Session, 
    owner_id: int, 
    skip: int = 0, 
    limit: int = 100,
    category: str = None
):
    """Get items for a specific owner with optional filters"""
    query = db.query(Item).filter(Item.owner_id == owner_id)
    
    if category:
        query = query.filter(Item.category == category)
    
    return query.offset(skip).limit(limit).all()


def create_item(db: Session, item: ItemCreate, owner_id: int):
    db_item = Item(
        **item.model_dump(exclude={"img_url"}),
        owner_id=owner_id
    )
    
    # Handle img_url separately
    if item.img_url:
        db_item.img_url = item.img_url
    
    db.add(db_item)
    db.commit()
    db.refresh(db_item)
    
    # Generate CLIP embedding from image and add to vector database
    if item.img_url:
        try:
            embedding = analyzer._generate_clip_embedding(item.img_url)
            vector_db.add_item(
                item_id=str(db_item.id),
                embedding=embedding,
                metadata={
                    "title": item.title,
                    "category": item.category,
                    "garment_group": item.garment_group,
                    "owner_id": owner_id
                }
            )
        except Exception as e:
            print(f"Warning: Failed to generate embedding for item {db_item.id}: {e}")
    
    return db_item


def update_item(db: Session, item_id: int, item_data):
    db_item = db.query(Item).filter(Item.id == item_id).first()
    if db_item:
        update_data = item_data.model_dump(exclude_unset=True) if hasattr(item_data, 'model_dump') else item_data
        
        # Check if img_url was updated
        img_url_updated = "img_url" in update_data
        
        for key, value in update_data.items():
            setattr(db_item, key, value)
        
        db.commit()
        db.refresh(db_item)
        
        # Update in vector database if image changed
        if img_url_updated and db_item.img_url:
            try:
                embedding = analyzer._generate_clip_embedding(db_item.img_url)
                vector_db.update_item(
                    item_id=str(item_id),
                    embedding=embedding,
                    metadata={
                        "title": db_item.title,
                        "category": db_item.category,
                        "garment_group": getattr(db_item, 'garment_group', None),
                        "owner_id": db_item.owner_id
                    }
                )
            except Exception as e:
                print(f"Warning: Failed to update embedding for item {item_id}: {e}")
    
    return db_item


def delete_item(db: Session, item_id: int):
    db_item = db.query(Item).filter(Item.id == item_id).first()
    if db_item:
        # Delete from vector database
        vector_db.delete_item(item_id=str(item_id))
        
        # Delete from storage service ChromaDB instance
        try:
            from app.services.storage_service import get_storage_service
            storage_service = get_storage_service()
            storage_service.delete_garment(str(item_id))
        except Exception as e:
            print(f"Warning: Failed to delete from storage service ChromaDB: {e}")
        
        db.delete(db_item)
        db.commit()
        return True
    return False


def search_items_vector(db: Session, query_embedding: List[float], limit: int = 10, filters: dict = None):
    """Search items using CLIP embedding similarity"""
    where_clause = None
    if filters:
        where_conditions = []
        
        if filters.get("category"):
            where_conditions.append({"category": {"$eq": filters["category"]}})
        
        if filters.get("garment_group"):
            garment_filter = filters["garment_group"]
            if isinstance(garment_filter, dict) and "$in" in garment_filter:
                # Handle $in operator for garment_group
                where_conditions.append({"garment_group": {"$in": garment_filter["$in"]}})
            else:
                # Handle exact match
                where_conditions.append({"garment_group": {"$eq": garment_filter}})
        
        if filters.get("owner_id"):
            where_conditions.append({"owner_id": {"$eq": str(filters["owner_id"])}})
        
        if filters.get("exclude_id"):
            # Handle $ne operator to exclude specific item ID
            where_conditions.append({"id": {"$ne": str(filters["exclude_id"])}})
        
        if where_conditions:
            if len(where_conditions) == 1:
                where_clause = where_conditions[0]
            else:
                where_clause = {"$and": where_conditions}
    
    results = vector_db.search_similar_items(
        query_embedding=query_embedding,
        n_results=limit,
        where=where_clause
    )
    
    if not results["ids"][0]:
        return []
    
    # Get items from database
    item_ids = [int(id) for id in results["ids"][0]]
    items = db.query(Item).filter(Item.id.in_(item_ids)).all()
    
    # Sort by similarity score
    items_dict = {item.id: item for item in items}
    sorted_items = []
    for item_id in item_ids:
        if item_id in items_dict:
            sorted_items.append(items_dict[item_id])
    
    return sorted_items
