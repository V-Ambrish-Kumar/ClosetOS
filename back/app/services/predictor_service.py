from typing import Tuple, Optional
from PIL import Image
import os
import uuid
from abc import ABC, abstractmethod

from app.schemas.analysis import GarmentAttributes


class BackgroundRemover(ABC):
    """Abstract base class for background removal services"""
    
    @abstractmethod
    async def remove_background(self, image_path: str) -> str:
        """Remove background from image and return path to processed image"""
        pass


class RembgService(BackgroundRemover):
    """Background removal using rembg library"""
    
    async def remove_background(self, image_path: str) -> str:
        """Remove background using rembg and save processed image"""
        try:
            import rembg
            from rembg import new_session
            
            # Create session for background removal
            session = new_session('u2net')
            
            processed_dir = "uploads/processed"
            os.makedirs(processed_dir, exist_ok=True)
            
            filename = os.path.basename(image_path)
            processed_filename = f"bg_removed_{uuid.uuid4()}_{filename}"
            processed_path = os.path.join(processed_dir, processed_filename)
            
            # Perform background removal
            with open(image_path, "rb") as input_file:
                input_data = input_file.read()
            
            output_data = rembg.remove(input_data, session=session)
            
            with open(processed_path, "wb") as output_file:
                output_file.write(output_data)
            
            return processed_path
        except Exception as e:
            raise Exception(f"Background removal failed: {str(e)}")


class CategoryPredictor(ABC):
    """Abstract base class for garment category prediction"""
    
    @abstractmethod
    async def predict_category(self, image_path: str) -> Tuple[int, float]:
        """Predict garment category and return (category_index, confidence)"""
        pass


class ResNet34Predictor(CategoryPredictor):
    """Custom ResNet34 model for garment category prediction"""
    
    def __init__(self):
        from app.models.resnet34_model import get_resnet34_model
        self.model = get_resnet34_model()
    
    async def predict_category(self, image_path: str) -> Tuple[int, float]:
        """Predict garment category using custom ResNet34"""
        try:
            # Use the actual ResNet34 model
            category_index, confidence = self.model.predict_category(image_path)
            
            # Map to garment_labels index for consistency
            garment_category_index = self.model.map_to_garment_attributes_index(category_index)
            
            return garment_category_index, confidence
        except Exception as e:
            raise Exception(f"ResNet34 category prediction failed: {str(e)}")


class AttributePredictor(ABC):
    """Abstract base class for garment attribute prediction using CLIP"""
    
    @abstractmethod
    async def predict_attributes(self, image_path: str) -> GarmentAttributes:
        """Predict garment attributes using CLIP"""
        pass


class CLIPAttributePredictor(AttributePredictor):
    """CLIP-based garment attribute predictor"""
    
    async def predict_attributes(self, image_path: str) -> GarmentAttributes:
        """Predict garment attributes using OpenAI CLIP"""
        try:
            # TODO: Implement actual CLIP inference
            # For now, return mock attributes
            import random
            from app.schemas.analysis import GarmentAttributes
            from app.constants.garment_labels import get_garment_group_from_category_index, get_label
            
            category_index = random.randint(0, 20)
            garment_group_label = get_garment_group_from_category_index(category_index)
            
            return GarmentAttributes(
                category=get_label("category", category_index),
                color=get_label("color", random.randint(0, 15)),
                pattern=get_label("pattern", random.randint(0, 8)),
                material=get_label("material", random.randint(0, 10)),
                garment_group=garment_group_label,
                formality=get_label("formality", random.randint(0, 4))
            )
        except Exception as e:
            raise Exception(f"Attribute prediction failed: {str(e)}")


class PredictorService:
    """Main predictor service orchestrating the analysis pipeline"""
    
    def __init__(
        self,
        background_remover: BackgroundRemover,
        category_predictor: CategoryPredictor,
        attribute_predictor: AttributePredictor
    ):
        self.background_remover = background_remover
        self.category_predictor = category_predictor
        self.attribute_predictor = attribute_predictor
    
    async def analyze_garment(self, image_path: str, title: str = "New Garment") -> dict:
        """
        Complete garment analysis pipeline:
        1. Background removal
        2. Category prediction (ResNet34)
        3. Attribute prediction (CLIP)
        """
        try:
            # Step 1: Remove background
            bg_removed_path = await self.background_remover.remove_background(image_path)
            
            # Step 2: Predict category with ResNet34
            category_index, category_confidence = await self.category_predictor.predict_category(bg_removed_path)
            
            # Step 3: Predict attributes with CLIP
            attributes = await self.attribute_predictor.predict_attributes(bg_removed_path)
            
            # Override category from attributes with ResNet34 prediction for consistency
            attributes.category = category_index
            
            return {
                "bg_removed_path": bg_removed_path,
                "category_index": category_index,
                "category_confidence": category_confidence,
                "attributes": attributes,
                "title": title
            }
            
        except Exception as e:
            raise Exception(f"Garment analysis failed: {str(e)}")


# Dependency injection setup
def get_predictor_service() -> PredictorService:
    """Factory function for predictor service dependency injection"""
    return PredictorService(
        background_remover=RembgService(),
        category_predictor=ResNet34Predictor(),
        attribute_predictor=CLIPAttributePredictor()
    )
