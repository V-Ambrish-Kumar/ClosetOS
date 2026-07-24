from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_
from app.core.database import get_db
from app.api.endpoints.auth import get_current_active_user
from app.models.user import User as UserModel
from app.models.item import Item
from app.models.item_image import ItemImage
import uuid
from app.services.Predictor import create_item_with_prediction
from app.crud.item import get_items_by_owner
from PIL import Image
import io

router = APIRouter()


@router.post("/upload")
async def upload_and_analyze_garment(
    file: UploadFile = File(...),
    title: str = "New Garment",
    current_user: UserModel = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    
    try:
        if not file.content_type or not file.content_type.startswith("image/"):
            raise HTTPException(status_code=400, detail="File must be an image")
        
        content = await file.read()
        if not file.filename:
            raise HTTPException(status_code=400, detail="File must have a filename")

        file_extension = file.filename.split(".")[-1]
        unique_filename = f"{uuid.uuid4()}.{file_extension}"
        img = Image.open(io.BytesIO(content))
        item_id = create_item_with_prediction(
            unique_filename, img, title, owner_id=current_user.id
        )
        return {"message": "File uploaded and analyzed successfully", "item_id": item_id}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error processing file: {str(e)}")


@router.get("/")
async def get_user_items(
    category: str = None,
    current_user: UserModel = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Get all items for the authenticated user with optional category filtering"""
    try:
        items = get_items_by_owner(db, current_user.id, category=category)
        
        # Format response with image URLs and laundry status
        result = []
        for item in items:
            # Get image for this item
            image = db.query(ItemImage).filter(ItemImage.item_id == item.id).first()
            
            # Get laundry status for this item
            from app.models.laundry import Laundry
            laundry_entry = db.query(Laundry).filter(Laundry.item_id == item.id).first()
            in_laundry = laundry_entry.in_laundry if laundry_entry else False
            
            item_data = {
                "id": item.id,
                "title": item.title,
                "category": item.category,
                "garment_group": item.garment_group,
                "color": item.color,
                "pattern": item.pattern,
                "material": item.material,
                "formality": item.formality,
                "is_owned": item.is_owned,
                "in_laundry": in_laundry,
                "created_at": item.created_at,
                "image_url": image.url if image else None
            }
            result.append(item_data)
        
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving items: {str(e)}")


@router.get("/image/{item_id}")
async def get_item_image(
    item_id: int,
    current_user: UserModel = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    print("started")
    try:
        # Validate item_id is a positive integer
        if not isinstance(item_id, int) or item_id <= 0:
            raise HTTPException(status_code=400, detail="Invalid item ID")
        
        item = db.query(Item).filter(Item.id == item_id).first()
        if not item:
            raise HTTPException(status_code=404, detail="Item not found")
        
        if item.owner_id != current_user.id:
            raise HTTPException(status_code=403, detail="Not authorized to access this item")
        
        image = db.query(ItemImage).filter(ItemImage.item_id == item_id).first()
        if not image:
            raise HTTPException(status_code=404, detail="Image not found for this item")
        print(image.url)
        return {"url": image.url, "item_id": item_id}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving image: {str(e)}")


@router.put("/{item_id}")
async def update_item_attributes(
    item_id: int,
    updates: dict,
    current_user: UserModel = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    try:
        # Validate item_id is a positive integer
        if not isinstance(item_id, int) or item_id <= 0:
            raise HTTPException(status_code=400, detail="Invalid item ID")
        
        item = db.query(Item).filter(Item.id == item_id).first()
        if not item:
            raise HTTPException(status_code=404, detail="Item not found")
        
        if item.owner_id != current_user.id:
            raise HTTPException(status_code=403, detail="Not authorized to update this item")
        
        # Update item attributes if provided
        if "title" in updates:
            item.title = updates["title"]
        if "category" in updates:
            item.category = updates["category"]
        if "garment_group" in updates:
            item.garment_group = updates["garment_group"]
        if "color" in updates:
            item.color = updates["color"]
        if "pattern" in updates:
            item.pattern = updates["pattern"]
        if "material" in updates:
            item.material = updates["material"]
        if "formality" in updates:
            item.formality = updates["formality"]
        
        db.commit()
        db.refresh(item)
        
        return {
            "success": True,
            "message": "Item attributes updated successfully",
            "item_id": item_id,
        }
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error updating item attributes: {str(e)}")


@router.get("/{item_id}/attributes")
async def get_item_attributes(
    item_id: int,
    current_user: UserModel = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    try:
        # Validate item_id is a positive integer
        if not isinstance(item_id, int) or item_id <= 0:
            raise HTTPException(status_code=400, detail="Invalid item ID")
        
        item = db.query(Item).filter(Item.id == item_id).first()
        if not item:
            raise HTTPException(status_code=404, detail="Item not found")
        
        if item.owner_id != current_user.id:
            raise HTTPException(status_code=403, detail="Not authorized to access this item")
        
        return {
            "id": item.id,
            "title": item.title,
            "category": item.category,
            "garment_group": item.garment_group,
            "color": item.color,
            "pattern": item.pattern,
            "material": item.material,
            "formality": item.formality,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving item attributes: {str(e)}")


@router.get("/owned/ids")
async def get_owned_item_ids(
    current_user: UserModel = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Get owned item IDs categorized by garment type (excluding items in laundry)"""
    try:
        # Get all owned items for the user that are not in laundry
        from app.models.laundry import Laundry
        
        items = db.query(Item).outerjoin(Laundry).filter(
            and_(
                Item.owner_id == current_user.id,
                Item.is_owned == True,
                or_(Laundry.in_laundry == False, Laundry.in_laundry.is_(None))
            )
        ).all()
        
        # Categorize IDs by garment group
        all_ids = []
        top_ids = []
        bottom_ids = []
        dress_ids = []
        
        for item in items:
            all_ids.append(item.id)
            if item.garment_group and item.garment_group.lower() == "top":
                top_ids.append(item.id)
            elif item.garment_group and item.garment_group.lower() == "bottom":
                bottom_ids.append(item.id)
            elif item.garment_group and item.garment_group.lower() == "dress":
                dress_ids.append(item.id)
        
        return {
            "all": all_ids,
            "top": top_ids,
            "bottom": bottom_ids,
            "dress": dress_ids
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving owned item IDs: {str(e)}")


@router.delete("/cleanup/unowned")
async def delete_unowned_items(
    current_user: UserModel = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Delete all items that are not owned (is_owned = False) along with their vectors and data"""
    try:
        # Get all unowned items for the current user
        unowned_items = db.query(Item).filter(
            Item.owner_id == current_user.id,
            Item.is_owned == False
        ).all()
        
        if not unowned_items:
            return {
                "success": True,
                "message": "No unowned items found to delete",
                "deleted_count": 0,
                "deleted_items": []
            }
        
        deleted_items = []
        deleted_count = 0
        
        for item in unowned_items:
            try:
                item_id = item.id
                
                # Delete associated images and physical files
                images = db.query(ItemImage).filter(ItemImage.item_id == item_id).all()
                for image in images:
                    # Delete physical image file
                    try:
                        import os
                        from pathlib import Path
                        
                        # Handle both relative and absolute URLs
                        if image.url.startswith("/"):
                            image_path = Path("." + image.url)
                        else:
                            image_path = Path(image.url)
                        
                        if image_path.exists():
                            os.remove(image_path)
                            print(f"Deleted image file: {image_path}")
                    except Exception as file_error:
                        print(f"Failed to delete image file {image.url}: {file_error}")
                    
                    db.delete(image)
                
                # Delete vector embedding from ChromaDB
                try:
                    from app.core.vector_db import vector_db
                    vector_db.delete_item(str(item_id))
                    print(f"Deleted vector embedding for item {item_id}")
                except Exception as vector_error:
                    print(f"Failed to delete vector embedding for item {item_id}: {vector_error}")
                
                # Delete prediction data
                try:
                    from app.models.prediction import Prediction
                    prediction = db.query(Prediction).filter(Prediction.item_id == item_id).first()
                    if prediction:
                        db.delete(prediction)
                        print(f"Deleted prediction data for item {item_id}")
                except Exception as pred_error:
                    print(f"Failed to delete prediction data for item {item_id}: {pred_error}")
                
                # Delete laundry entries
                try:
                    from app.models.laundry import Laundry
                    laundry_entries = db.query(Laundry).filter(Laundry.item_id == item_id).all()
                    for laundry in laundry_entries:
                        db.delete(laundry)
                    if laundry_entries:
                        print(f"Deleted {len(laundry_entries)} laundry entries for item {item_id}")
                except Exception as laundry_error:
                    print(f"Failed to delete laundry entries for item {item_id}: {laundry_error}")
                
                # Delete the item
                db.delete(item)
                
                deleted_items.append({
                    "item_id": item_id,
                    "title": item.title,
                    "category": item.category
                })
                deleted_count += 1
                
            except Exception as item_error:
                print(f"Failed to delete item {item.id}: {item_error}")
                db.rollback()
                continue
        
        # Commit all deletions
        db.commit()
        
        return {
            "success": True,
            "message": f"Successfully deleted {deleted_count} unowned items",
            "deleted_count": deleted_count,
            "deleted_items": deleted_items
        }
        
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error deleting unowned items: {str(e)}")


@router.get("/cleanup/unowned")
async def get_unowned_items(
    current_user: UserModel = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Get all items that are not owned (is_owned = False) for review before deletion"""
    try:
        # Get all unowned items for the current user
        unowned_items = db.query(Item).filter(
            Item.owner_id == current_user.id,
            Item.is_owned == False
        ).all()
        
        result = []
        for item in unowned_items:
            # Get image for this item
            image = db.query(ItemImage).filter(ItemImage.item_id == item.id).first()
            
            item_data = {
                "id": item.id,
                "title": item.title,
                "category": item.category,
                "garment_group": item.garment_group,
                "color": item.color,
                "pattern": item.pattern,
                "material": item.material,
                "formality": item.formality,
                "created_at": item.created_at,
                "image_url": image.url if image else None
            }
            result.append(item_data)
        
        return {
            "success": True,
            "unowned_count": len(result),
            "unowned_items": result
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving unowned items: {str(e)}")


@router.delete("/{item_id}")
async def delete_item(
    item_id: int,
    current_user: UserModel = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    try:
        # Validate item_id is a positive integer
        if not isinstance(item_id, int) or item_id <= 0:
            raise HTTPException(status_code=400, detail="Invalid item ID")
        
        item = db.query(Item).filter(Item.id == item_id).first()
        if not item:
            raise HTTPException(status_code=404, detail="Item not found")
        
        if item.owner_id != current_user.id:
            raise HTTPException(status_code=403, detail="Not authorized to delete this item")
        
        # Delete associated images first and remove physical files
        images = db.query(ItemImage).filter(ItemImage.item_id == item_id).all()
        for image in images:
            # Delete physical image file
            try:
                import os
                from pathlib import Path
                
                # Handle both relative and absolute URLs
                if image.url.startswith("/"):
                    image_path = Path("." + image.url)
                else:
                    image_path = Path(image.url)
                
                if image_path.exists():
                    os.remove(image_path)
                    print(f"Deleted image file: {image_path}")
            except Exception as file_error:
                print(f"Failed to delete image file {image.url}: {file_error}")
                # Continue with database deletion even if file deletion fails
            
            db.delete(image)
        
        # Delete vector embedding from ChromaDB
        try:
            from app.core.vector_db import vector_db
            vector_db.delete_item(str(item_id))
            print(f"Deleted vector embedding for item {item_id}")
        except Exception as vector_error:
            print(f"Failed to delete vector embedding for item {item_id}: {vector_error}")
            # Continue with database deletion even if vector deletion fails
        
        # Delete prediction data
        try:
            from app.models.prediction import Prediction
            prediction = db.query(Prediction).filter(Prediction.item_id == item_id).first()
            if prediction:
                db.delete(prediction)
                print(f"Deleted prediction data for item {item_id}")
        except Exception as pred_error:
            print(f"Failed to delete prediction data for item {item_id}: {pred_error}")
            # Continue with database deletion even if prediction deletion fails
        
        # Delete laundry entries
        try:
            from app.models.laundry import Laundry
            laundry_entries = db.query(Laundry).filter(Laundry.item_id == item_id).all()
            for laundry in laundry_entries:
                db.delete(laundry)
            if laundry_entries:
                print(f"Deleted {len(laundry_entries)} laundry entries for item {item_id}")
        except Exception as laundry_error:
            print(f"Failed to delete laundry entries for item {item_id}: {laundry_error}")
            # Continue with database deletion even if laundry deletion fails
        
        # Delete the item
        db.delete(item)
        db.commit()
        
        return {
            "success": True,
            "message": "Item and all associated data deleted successfully",
            "item_id": item_id,
        }
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error deleting item: {str(e)}")


@router.put("/{item_id}/owned")
async def set_item_owned(
    item_id: int,
    current_user: UserModel = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    try:
        # Validate item_id is a positive integer
        if not isinstance(item_id, int) or item_id <= 0:
            raise HTTPException(status_code=400, detail="Invalid item ID")
        
        item = db.query(Item).filter(Item.id == item_id).first()
        if not item:
            raise HTTPException(status_code=404, detail="Item not found")
        
        if item.owner_id != current_user.id:
            raise HTTPException(status_code=403, detail="Not authorized to update this item")
        
        item.is_owned = True
        db.commit()
        db.refresh(item)
        
        return {
            "success": True,
            "message": "Item marked as owned successfully",
            "item_id": item_id,
        }
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error marking item as owned: {str(e)}")
