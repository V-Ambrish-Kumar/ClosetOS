from sqlalchemy import Column, Integer, String, ForeignKey, DateTime
from sqlalchemy.orm import relationship
from app.core.database import Base
import datetime

class ItemImage(Base):
    __tablename__ = "item_images"
    
    id = Column(Integer, primary_key=True, index=True)
    url = Column(String, nullable=False)
    item_id = Column(Integer, ForeignKey("items.id"), nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.now)
    
    item = relationship("Item", back_populates="images")

