from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional


class LaundryBase(BaseModel):
    wear_date: Optional[datetime] = None
    wash_date: Optional[datetime] = None
    wear_count: int = 0
    in_laundry: bool = False


class LaundryCreate(LaundryBase):
    user_id: int
    item_id: int


class LaundryUpdate(BaseModel):
    wear_date: Optional[datetime] = None
    wash_date: Optional[datetime] = None
    wear_count: Optional[int] = None
    in_laundry: Optional[bool] = None


class Laundry(LaundryBase):
    id: int
    user_id: int
    item_id: int
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class LaundryItem(BaseModel):
    id: int
    title: str
    category: str
    color: str
    material: str
    pattern: str
    formality: str
    garment_group: str
    image_url: str
    wear_count: int
    in_laundry: bool
    wear_date: Optional[datetime] = None
    wash_date: Optional[datetime] = None
    
    class Config:
        from_attributes = True
    
    def get_status(self) -> str:
        return "worn" if self.in_laundry else "clean"


class LaundryResponse(BaseModel):
    success: bool
    message: str
    data: Optional[Laundry] = None


class LaundryStatus(BaseModel):
    item_id: int
    in_laundry: bool
    wear_count: int
    wear_date: Optional[datetime] = None
    wash_date: Optional[datetime] = None
