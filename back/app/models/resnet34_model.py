import torch
import torch.nn as nn
from torchvision import transforms, models
from PIL import Image
import json
import os
from typing import Tuple, List

from app.schemas.analysis import GarmentAttributes
from app.constants.garment_labels import GARMENT_LABELS


class ResNet34GarmentClassifier:
    
    def __init__(self, model_path: str = None):
        if model_path is None:
            model_path = os.path.join(os.path.dirname(__file__), "best_resnet34.pth")
        
        self.model_path = model_path
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        
        self.model = None
        self.labels = GARMENT_LABELS["category"]
        self.transform = None
        
        self._load_model()
        self._setup_transforms()
    
    def _load_model(self):
        try:
            checkpoint = torch.load(self.model_path, map_location='cpu')
            state_dict = checkpoint['model_state']
            
            self.model = models.resnet34(weights=None)
            
            num_features = self.model.fc.in_features
            num_classes = len(self.labels)
            
            self.model.fc = nn.Linear(num_features, num_classes)
                
            self.model.load_state_dict(state_dict)
            self.model.to(self.device)
            self.model.eval()
            
        except Exception as e:
            import traceback
            traceback.print_exc()
            raise Exception(f"Failed to load ResNet34 model: {str(e)}")
    
    def _setup_transforms(self):
        self.transform = transforms.Compose([
           transforms.Resize((224, 224)),
            transforms.ToTensor(),
            transforms.Normalize(mean=[0.485, 0.456, 0.406], 
                                std=[0.229, 0.224, 0.225])
        ])
    
    def predict_category(self, image: Image.Image) -> Tuple[str, float]:
        image = image.convert('RGB')
        try:
            image_tensor = self.transform(image).unsqueeze(0).to(self.device)
            
            with torch.no_grad():
                outputs = self.model(image_tensor)
                probabilities = torch.nn.functional.softmax(outputs, dim=1)
                confidence, predicted = torch.max(probabilities, 1)
                category_index = predicted.item()
                confidence_score = confidence.item()
                
                return self.labels[category_index], confidence_score
                
        except Exception as e:
            raise Exception(f"Failed to predict category: {str(e)}")
    
    def get_all_labels(self) -> List[str]:
        return self.labels.copy()
    
    def map_to_garment_attributes_index(self, category_index: int) -> int:
        """Map model output to garment attributes index (for backward compatibility)"""
        if 0 <= category_index < len(self.labels):
            return category_index
        return len(self.labels) - 1


_resnet34_model = None

def get_resnet34_model() -> ResNet34GarmentClassifier:
    global _resnet34_model
    if _resnet34_model is None:
        _resnet34_model = ResNet34GarmentClassifier()
    return _resnet34_model
