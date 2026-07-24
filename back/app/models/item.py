from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Boolean
import datetime
from sqlalchemy.orm import relationship
from app.core.database import Base

class Item(Base):
    __tablename__ = "items"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, index=True)
    category = Column(String, index=True)
    garment_group = Column(String, index=True, nullable=True)
    color = Column(String, nullable=True)
    pattern = Column(String, nullable=True)
    material = Column(String, nullable=True)
    formality = Column(String, nullable=True)
    is_owned = Column(Boolean, default=False, nullable=False)
    owner_id = Column(Integer, ForeignKey('users.id'), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.now)
    updated_at = Column(DateTime, default=datetime.datetime.now, onupdate=datetime.datetime.now)

    owner = relationship("User", back_populates="items")
    laundry_entries = relationship("Laundry", back_populates="item")
    images = relationship("ItemImage", back_populates="item")
    laundry_status = relationship("LaundryStatus", back_populates="item")
    prediction = relationship("Prediction", back_populates="item", uselist=False)
