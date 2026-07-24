from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Float
import datetime
from sqlalchemy.orm import relationship
from app.core.database import Base

class Prediction(Base):
    __tablename__ = "predictions"

    id = Column(Integer, primary_key=True, index=True)
    item_id = Column(Integer, ForeignKey('items.id'), nullable=False)
    
    predicted_category = Column(String, nullable=False)
    category_confidence = Column(Float, nullable=False)
    
    predicted_garment_group = Column(String, nullable=False)
    garment_group_confidence = Column(Float, nullable=False)
    
    predicted_pattern = Column(String, nullable=False)
    pattern_confidence = Column(Float, nullable=False)
    
    predicted_color = Column(String, nullable=False)
    color_confidence = Column(Float, nullable=False)
    
    predicted_formality = Column(String, nullable=False)
    formality_confidence = Column(Float, nullable=False)
    
    predicted_material = Column(String, nullable=False)
    material_confidence = Column(Float, nullable=False)
    
    created_at = Column(DateTime, default=datetime.datetime.now)
    
    item = relationship("Item", back_populates="prediction")
