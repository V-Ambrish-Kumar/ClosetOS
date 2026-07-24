from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Boolean
from sqlalchemy.orm import relationship
from app.core.database import Base
import datetime

class Laundry(Base):
    __tablename__ = "laundry"
    
    id = Column(Integer, primary_key=True, index=True)
    wear_date = Column(DateTime, nullable=True)
    wash_date = Column(DateTime, nullable=True)
    wear_count = Column(Integer, default=0, nullable=False)
    in_laundry = Column(Boolean, default=False, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    item_id = Column(Integer, ForeignKey("items.id"), nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.now, nullable=False)
    updated_at = Column(DateTime, default=datetime.datetime.now, onupdate=datetime.datetime.now, nullable=False)
    
    
    user = relationship("User", back_populates="laundry_entries")
    item = relationship("Item", back_populates="laundry_entries")
    

class LaundryStatus(Base):
    __tablename__ = "laundry_status"
    
    id = Column(Integer, primary_key=True, index=True)
    item_id = Column(Integer, ForeignKey("items.id"), nullable=False)
    in_laundry = Column(Boolean, default=False, nullable=False)
    wear_count = Column(Integer, default=0, nullable=False)
    wear_date = Column(DateTime, nullable=True)
    wash_date = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.now, nullable=False)
    updated_at = Column(DateTime, default=datetime.datetime.now, onupdate=datetime.datetime.now, nullable=False)
    
    item = relationship("Item", back_populates="laundry_status")
    
