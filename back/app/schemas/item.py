from pydantic import BaseModel, Field
from typing import Optional, List, Any
from datetime import datetime


class ItemBase(BaseModel):
    title: str
    category: Optional[str] = None
    garment_group: Optional[str] = None
    color: Optional[str] = None
    pattern: Optional[str] = None
    material: Optional[str] = None
    formality: Optional[str] = None
    occasions: Optional[str] = None
    is_owned: Optional[bool] = False


class ItemCreate(ItemBase):
    img_url: Optional[str] = None


class ItemUpdate(BaseModel):
    title: Optional[str] = None
    category: Optional[str] = None
    garment_group: Optional[str] = None
    color: Optional[str] = None
    pattern: Optional[str] = None
    material: Optional[str] = None
    formality: Optional[str] = None
    occasions: Optional[str] = None
    img_url: Optional[str] = None
    is_owned: Optional[bool] = None


class Item(ItemBase):
    id: int
    owner_id: int
    img_url: Optional[str] = None
    created_at: datetime
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class ItemSearch(BaseModel):
    query: str
    category: Optional[str] = None
    limit: int = 10
