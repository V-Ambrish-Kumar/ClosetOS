from sqlalchemy.orm import Session
from app.models.item_image import ItemImage
from app.schemas.item_image import ItemImageCreate
from typing import List


def get_item_images(db: Session, item_id: int) -> List[ItemImage]:
    """Get all images for an item"""
    return db.query(ItemImage).filter(ItemImage.item_id == item_id).all()


def create_item_image(db: Session, image: ItemImageCreate) -> ItemImage:
    """Create a new item image"""
    db_image = ItemImage(**image.model_dump())
    db.add(db_image)
    db.commit()
    db.refresh(db_image)
    return db_image



def delete_item_images(db: Session, item_id: int) -> int:
    """Delete all images for an item"""
    deleted_count = db.query(ItemImage).filter(ItemImage.item_id == item_id).count()
    db.query(ItemImage).filter(ItemImage.item_id == item_id).delete()
    db.commit()
    return deleted_count


def delete_item_image(db: Session, image_id: int) -> bool:
    """Delete a specific item image"""
    db_image = db.query(ItemImage).filter(ItemImage.id == image_id).first()
    if db_image:
        db.delete(db_image)
        db.commit()
        return True
    return False
