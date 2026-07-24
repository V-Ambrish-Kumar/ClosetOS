from pydantic import BaseModel
from datetime import datetime


class ItemImageBase(BaseModel):
    url: str


class ItemImageCreate(ItemImageBase):
    item_id: int


class ItemImage(ItemImageBase):
    id: int
    item_id: int
    created_at: datetime

    class Config:
        from_attributes = True
