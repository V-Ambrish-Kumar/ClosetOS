import re
import random
import os
from pathlib import Path
from typing import List, Dict, Optional, Tuple
import numpy as np
from PIL import Image
import torch
import torch.nn.functional as F
import chromadb
from chromadb.config import Settings
from sqlalchemy.orm import Session

from app.schemas.analysis import (
    ItemAnalysisResponse, 
    PriceRange, 
    GarmentAnalysisResponse,
    GarmentAttributes,
    SimilarGarment,
    CombinationGarment
)
from app.constants.garment_labels import (
    GARMENT_LABELS, get_labels, get_label, get_index, 
    get_garment_group_from_category, get_garment_group_from_category_index
)


class ItemAnalyzer:
    """AI-powered item analysis service with ML inference and vector database"""
    
    def __init__(self):
        # Use garment labels from constants
        self.garment_labels = GARMENT_LABELS
        
        # Initialize ML models
        self._init_category_model()
        self._init_clip_model()
        self._init_vector_database()
    
    def _init_category_model(self):
        """Initialize custom ResNet34 model for category prediction"""
        try:
            import torchvision.models as models
            import torch.nn as nn
            
            # Load ResNet34 architecture
            self.category_model = models.resnet34(weights=None)
            self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
            # Modify final layer for garment classification
            num_categories = len(self.garment_labels["category"])
            self.category_model.fc = nn.Linear(self.category_model.fc.in_features, num_categories)
            
            # Load your custom trained model with special handling for wrapper structure
            try:
                # Use cross-platform path handling
                model_path = Path(__file__).parent.parent.parent / "models" / "best_resnet34.pth"
                checkpoint = torch.load(str(model_path), map_location=self.device)
                
                # Handle the wrapper dictionary structure
                if isinstance(checkpoint, dict):
                    
                    # Extract the actual model state dict
                    if 'model_state' in checkpoint:
                        state_dict = checkpoint['model_state']
                    elif 'state_dict' in checkpoint:
                        state_dict = checkpoint['state_dict']
                    elif 'model' in checkpoint:
                        state_dict = checkpoint['model']
                    else:
                        # Assume the checkpoint itself is the state dict
                        state_dict = checkpoint
                    
                    # Try loading with different strategies
                    try:
                        self.category_model.load_state_dict(state_dict, strict=True)
                    except RuntimeError as e:
                        # Try flexible loading
                        try:
                            self.category_model.load_state_dict(state_dict, strict=False)
                        except RuntimeError as flex_error:
                            # Manual key mapping for common issues
                            filtered_state_dict = {}
                            for key, value in state_dict.items():
                                # Remove 'module.' prefix if present (from DataParallel)
                                clean_key = key.replace('module.', '')
                                if clean_key in self.category_model.state_dict():
                                    filtered_state_dict[clean_key] = value
                            
                            if filtered_state_dict:
                                self.category_model.load_state_dict(filtered_state_dict, strict=False)
                            else:
                                raise Exception("No matching parameters found")
                else:
                    raise Exception("Invalid checkpoint format")
                    
            except Exception as model_error:
                raise model_error
            
            self.category_model.eval()
            
            import torchvision.transforms as transforms
            self.category_transform = transforms.Compose([
                transforms.Resize((224, 224)),
                transforms.ToTensor(),
                transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225])
            ])
        except Exception as e:
            self.category_model = None
            self.category_transform = None
    
    def _init_clip_model(self):
        """Initialize CLIP model for multi-attribute prediction"""
        try:
            # Import CLIP from the official GitHub repository
            import clip
            import torch
            
            # Load CLIP model
            device = "cuda" if torch.cuda.is_available() else "cpu"
            self.clip_model, self.clip_processor = clip.load("ViT-B/32", device=device, jit=False)
        except Exception as e:
            self.clip_model = None
            self.clip_processor = None
    
    def _init_vector_database(self):
        """Initialize ChromaDB for similarity search"""
        try:
            # Try to reset existing database if settings conflict
            try:
                self.chroma_client = chromadb.PersistentClient(path="./chroma_db")
                # Try to delete and recreate collection if it exists with wrong settings
                try:
                    self.chroma_client.delete_collection("garments")
                except:
                    pass  # Collection doesn't exist or can't be deleted
            except Exception as e:
                # Fallback to in-memory database
                self.chroma_client = chromadb.Client()
            
            self.garment_collection = self.chroma_client.get_or_create_collection(
                name="garments",
                metadata={"hnsw:space": "cosine"}
            )
        except Exception as e:
            # Fallback to in-memory database
            try:
                self.chroma_client = chromadb.Client()
                self.garment_collection = self.chroma_client.get_or_create_collection(
                    name="garments",
                    metadata={"hnsw:space": "cosine"}
                )
            except Exception as fallback_error:
                self.chroma_client = None
                self.garment_collection = None
    
    def analyze_garment(self, image_url: str, title: str = "New Garment") -> GarmentAnalysisResponse:
        """Analyze garment image and return base attributes and buy score - Predictor Phase"""
        
        # Generate ML-based analysis
        garment_attributes = self._generate_garment_attributes(image_url, title)
        buy_score = self._calculate_buy_score(garment_attributes)
        
        return GarmentAnalysisResponse(
            name=title,
            bgless_image=image_url,
            garment_attributes=garment_attributes,
            buy_score=buy_score,
            usage_score=0,  # No usage score for new garments
            similar_garments=[],  # Empty arrays - will be filled by endpoint
            combinational_garments=[]  # Empty arrays - will be filled by endpoint
        )
    
    def _generate_garment_attributes(self, image_url: str, title: str) -> GarmentAttributes:
        """Generate garment attributes using ML inference"""
        try:
            # Use cross-platform path handling
            image_path = Path(image_url.lstrip("/"))
            
            if not image_path.exists():
                return self._fallback_text_prediction(title)
            
            image = Image.open(str(image_path)).convert('RGB')
            
            # Predict category using ResNet34
            category_index = self._predict_category(image)
            
            # Predict other attributes using CLIP
            color_index = self._predict_attribute_with_clip(image, "color", category_index)
            
            pattern_index = self._predict_attribute_with_clip(image, "pattern", category_index)
            
            material_index = self._predict_attribute_with_clip(image, "material", category_index)
            
            formality_index = self._predict_attribute_with_clip(image, "formality", category_index)
            
            # Predict garment group based on category
            garment_group_label = get_garment_group_from_category_index(category_index)
            
            # Ensure all indices are valid (fallback to defaults if needed)
            color_index = max(0, min(color_index, len(self.garment_labels["color"]) - 1))
            pattern_index = max(0, min(pattern_index, len(self.garment_labels["pattern"]) - 1))
            material_index = max(0, min(material_index, len(self.garment_labels["material"]) - 1))
            formality_index = max(0, min(formality_index, len(self.garment_labels["formality"]) - 1))
            
            # Convert indices to string labels for the response
            category_label = get_label("category", category_index)
            color_label = get_label("color", color_index)
            pattern_label = get_label("pattern", pattern_index)
            material_label = get_label("material", material_index)
            formality_label = get_label("formality", formality_index)
            
            return GarmentAttributes(
                category=category_label,
                color=color_label,
                pattern=pattern_label,
                material=material_label,
                garment_group=garment_group_label,
                formality=formality_label
            )
            
        except Exception as e:
            return self._fallback_text_prediction(title)
    
    def _predict_category(self, image: Image.Image) -> int:
        """Predict garment category using custom ResNet34 model"""
        if self.category_model is None or self.category_transform is None:
            return 0  # Default to T-Shirt
        
        try:
            # Preprocess image
            input_tensor = self.category_transform(image).unsqueeze(0)
            
            # Get prediction
            with torch.no_grad():
                outputs = self.category_model(input_tensor)
                probabilities = F.softmax(outputs, dim=1)
                predicted_class = torch.argmax(probabilities, dim=1).item()
            
            # Ensure valid category index
            num_categories = len(self.garment_labels["category"])
            return min(predicted_class, num_categories - 1)
            
        except Exception as e:
            return 0  # Default to T-Shirt
    
    def _predict_attribute_with_clip(self, image: Image.Image, attribute_type: str, category_index: int) -> int:
        """Predict attributes (color, pattern, material, formality) using CLIP"""
        if self.clip_model is None or self.clip_processor is None:
            return 0  # Default to first option
        
        try:
            import torch
            import clip  # Import clip here to ensure it's available
            
            # Get attribute labels
            attribute_labels = self.garment_labels[attribute_type]
            
            # Create text prompts for each attribute option
            category_label = get_label("category", category_index).lower()
            prompts = [f"A {category_label} that is {label.lower()}" for label in attribute_labels]
            
            # Process inputs using GitHub CLIP API
            device = next(self.clip_model.parameters()).device
            
            # Tokenize text
            text_tokens = clip.tokenize(prompts).to(device)
            
            # Process image
            image_tensor = self.clip_processor(image).unsqueeze(0).to(device)
            
            # Get features
            with torch.no_grad():
                image_features = self.clip_model.encode_image(image_tensor)
                text_features = self.clip_model.encode_text(text_tokens)
                
                # Calculate similarity
                similarity = torch.cosine_similarity(image_features, text_features)
                
                probs = torch.softmax(similarity, dim=0)
                predicted_index = torch.argmax(probs).item()
                predicted_label = attribute_labels[predicted_index]
            
            # Ensure valid attribute index
            num_attributes = len(attribute_labels)
            return min(predicted_index, num_attributes - 1)
            
        except Exception as e:
            import traceback
            traceback.print_exc()
            return 0  # Default to first option
    
    def _fallback_text_prediction(self, title: str) -> GarmentAttributes:
        """Fallback prediction using simple keyword matching (removed old ML logic)"""
        title_lower = title.lower()
        
        # Simple keyword-based category prediction
        category_index = 0  # Default to 'T-Shirt'
        for index, label in enumerate(self.garment_labels["category"]):
            if label.lower() in title_lower:
                category_index = index
                break
        
        # Generate garment group from category
        garment_group_label = get_garment_group_from_category_index(category_index)
        
        category_label = get_label("category", category_index)
        color_label = get_label("color", 0)  # Default to 'Black'
        pattern_label = get_label("pattern", 0)  # Default to 'Solid'
        material_label = get_label("material", 0)  # Default to 'Cotton'
        formality_label = get_label("formality", 0)  # Default to 'Casual'
        
        return GarmentAttributes(
            category=category_label,
            color=color_label,
            pattern=pattern_label,
            material=material_label,
            garment_group=garment_group_label,
            formality=formality_label
        )
    
    
    def _calculate_buy_score(self, attributes: GarmentAttributes) -> int:
        """Calculate buy score based on garment attributes"""
        base_score = 70
        
        # Get actual labels from attributes (they're already strings now)
        color_label = attributes.color
        pattern_label = attributes.pattern
        material_label = attributes.material
        formality_label = attributes.formality
        
        # Add points for versatile colors
        if color_label in ["Black", "White", "Gray", "Navy", "Beige"]:
            base_score += 10
        
        # Add points for classic patterns
        if pattern_label in ["Solid", "Striped"]:
            base_score += 5
        
        # Add points for common materials
        if material_label in ["Cotton", "Denim", "Wool"]:
            base_score += 5
        
        # Add points for versatile formality
        if formality_label in ["Casual", "Semiformal"]:
            base_score += 10
        
        return min(100, max(0, base_score + random.randint(-10, 10)))
    
    def _calculate_usage_score(self, attributes: GarmentAttributes) -> int:
        """Calculate usage score based on garment attributes (for existing garments)"""
        base_score = 60
        
        # Add points for versatile colors
        if attributes.color in ["Black", "White", "Gray", "Navy", "Beige"]:
            base_score += 15
        
        # Add points for classic patterns
        if attributes.pattern in ["Solid", "Striped"]:
            base_score += 10
        
        # Add points for common materials
        if attributes.material in ["Cotton", "Denim", "Wool"]:
            base_score += 10
        
        # Add points for versatile formality
        if attributes.formality in ["Casual", "Business Casual"]:
            base_score += 15
        
        # Add points for practical garment groups
        if attributes.garment_group in ["Top", "Bottom"]:
            base_score += 10
        
        return min(100, max(0, base_score + random.randint(-5, 5)))
    
    def _get_recommendations(self, attributes: GarmentAttributes, db: Session, exclude_item_id: Optional[int] = None) -> Tuple[List[dict], List[dict]]:
        """Get similar and combinational garment recommendations"""
        try:
            # Create text description for embedding
            description = f"{attributes.color} {attributes.pattern} {attributes.material} {attributes.category}"
            
            # Convert to CLIP embedding
            query_embedding = self.embed_text_query(description)
            
            # Search for similar garments (same category)
            from app.crud import item as item_crud
            similar_items = item_crud.search_items_vector(
                db=db,
                query_embedding=query_embedding,
                limit=5,
                filters={"category": attributes.category, "exclude_id": exclude_item_id}
            )
            
            # Define complementary groups based on garment_group
            complementary_groups = {
                "Top": ["Bottom", "Outerwear"],
                "Bottom": ["Top", "Outerwear"], 
                "Outerwear": ["Top", "Bottom", "One Piece"],
                "One Piece": ["Outerwear"]
            }
            
            # Get complementary groups for the current item
            target_groups = complementary_groups.get(attributes.garment_group, [])
            
            # Search for combinational garments
            if target_groups:
                combinational_items = item_crud.search_items_vector(
                    db=db,
                    query_embedding=query_embedding,
                    limit=5,
                    filters={
                        "garment_group": {"$in": target_groups},
                        "exclude_id": exclude_item_id
                    }
                )
            else:
                combinational_items = []
            
            return similar_items, combinational_items
            
        except Exception as e:
            print(f"Error getting recommendations: {e}")
            return [], []
    
        
    def _generate_clip_embedding(self, image_path_or_url: str) -> List[float]:
        """Generate CLIP embedding for image similarity search from path/URL"""
        if self.clip_model is None or self.clip_processor is None:
            # Return random embedding as fallback
            return list(np.random.rand(512))
        
        try:
            import torch
            
            device = next(self.clip_model.parameters()).device
            
            # Load image from path or URL
            if image_path_or_url.startswith(('http://', 'https://')):
                import requests
                from io import BytesIO
                response = requests.get(image_path_or_url)
                image = Image.open(BytesIO(response.content)).convert('RGB')
            else:
                # Local file path - use cross-platform path handling
                image_path = Path(image_path_or_url.lstrip("/"))
                if not image_path.exists():
                    return list(np.random.rand(512))
                image = Image.open(str(image_path)).convert('RGB')
            
            # Process image using GitHub CLIP API
            image_tensor = self.clip_processor(image).unsqueeze(0).to(device)
            
            with torch.no_grad():
                image_features = self.clip_model.encode_image(image_tensor)
                # Normalize embedding
                embedding = image_features / image_features.norm(dim=-1, keepdim=True)
            
            return embedding.cpu().numpy().flatten().tolist()
            
        except Exception as e:
            return list(np.random.rand(512))
    
    def embed_text_query(self, text: str) -> List[float]:
        """Convert text query to CLIP embedding for similarity search"""
        if self.clip_model is None or self.clip_processor is None:
            # Return random embedding as fallback
            return list(np.random.rand(512))
        
        try:
            import torch
            import clip
            
            device = next(self.clip_model.parameters()).device
            
            # Tokenize text
            text_tokens = clip.tokenize([text]).to(device)
            
            with torch.no_grad():
                text_features = self.clip_model.encode_text(text_tokens)
                # Normalize embedding
                embedding = text_features / text_features.norm(dim=-1, keepdim=True)
            
            return embedding.cpu().numpy().flatten().tolist()
            
        except Exception as e:
            return list(np.random.rand(512))
    


# Global analyzer instance
analyzer = ItemAnalyzer()
