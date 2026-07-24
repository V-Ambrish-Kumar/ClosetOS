import logging
from typing import List, Dict, Any, Optional
import torch
from transformers import CLIPProcessor, CLIPModel
from PIL import Image
import requests
from io import BytesIO

logger = logging.getLogger(__name__)


class ClipService:
    """Service for CLIP-based image and text embeddings for vibe search"""
    
    def __init__(self, model_name: str = "openai/clip-vit-base-patch32"):
        self.model_name = model_name
        self.model = None
        self.processor = None
        self._load_model()
    
    def _load_model(self):
        """Load CLIP model and processor"""
        try:
            self.model = CLIPModel.from_pretrained(self.model_name)
            self.processor = CLIPProcessor.from_pretrained(self.model_name)
            logger.info(f"CLIP model {self.model_name} loaded successfully")
        except Exception as e:
            logger.error(f"Error loading CLIP model: {e}")
            # Fallback to mock implementation
            self.model = None
            self.processor = None
    
    def get_text_embedding(self, text: str) -> List[float]:
        """Get text embedding from CLIP model"""
        try:
            if not self.model or not self.processor:
                # Fallback mock embedding
                return self._get_mock_text_embedding(text)
            
            # Process text
            inputs = self.processor(text=text, return_tensors="pt", padding=True, truncation=True)
            
            # Get embeddings
            with torch.no_grad():
                text_features = self.model.get_text_features(**inputs)
                # Normalize embeddings - handle different model output formats
                try:
                    text_features = torch.nn.functional.normalize(text_features, p=2, dim=-1)
                except Exception as norm_error:
                    logger.warning(f"Normalization failed, using raw features: {norm_error}")
                
            return text_features.squeeze().tolist()
            
        except Exception as e:
            logger.error(f"Error getting text embedding: {e}")
            return self._get_mock_text_embedding(text)
    
    async def get_image_embedding(self, image_url: str) -> List[float]:
        """Get image embedding from CLIP model"""
        try:
            if not self.model or not self.processor:
                return self._get_mock_image_embedding(image_url)
            
            # Download and process image
            response = requests.get(image_url, timeout=10)
            image = Image.open(BytesIO(response.content))
            
            # Process image
            inputs = self.processor(images=image, return_tensors="pt", padding=True, truncation=True)
            
            # Get embeddings
            with torch.no_grad():
                image_features = self.model.get_image_features(**inputs)
                # Normalize embeddings - handle different model output formats
                image_features = torch.nn.functional.normalize(image_features, p=2, dim=-1)
                
            return image_features.squeeze().tolist()
            
        except Exception as e:
            logger.error(f"Error getting image embedding: {e}")
            return self._get_mock_image_embedding(image_url)
    
    async def similarity_search(self, text_embedding: List[float], image_embeddings: List[List[float]], top_k: int = 10) -> List[Dict[str, Any]]:
        """Search for most similar images based on text embedding"""
        try:
            if not text_embedding or not image_embeddings:
                return []
            
            # Convert to tensors
            text_tensor = torch.tensor(text_embedding)
            image_tensors = torch.tensor(image_embeddings)
            
            # Calculate cosine similarity
            similarities = torch.cosine_similarity(text_tensor.unsqueeze(0), image_tensors, dim=1)
            
            # Get top results
            top_indices = torch.topk(similarities, min(top_k, len(similarities))).indices.tolist()
            top_scores = similarities[top_indices].tolist()
            
            results = []
            for i, (idx, score) in enumerate(zip(top_indices, top_scores)):
                results.append({
                    'index': idx,
                    'similarity_score': score,
                    'rank': i + 1
                })
            
            return results
            
        except Exception as e:
            logger.error(f"Error in similarity search: {e}")
            return []
    
    def _get_mock_text_embedding(self, text: str) -> List[float]:
        """Mock text embedding for fallback"""
        # Simple hash-based mock embedding
        import hashlib
        hash_obj = hashlib.md5(text.encode())
        hash_hex = hash_obj.hexdigest()
        
        # Convert hex to float values
        embedding = []
        for i in range(0, len(hash_hex), 2):
            byte_val = int(hash_hex[i:i+2], 16)
            embedding.append((byte_val - 128) / 128.0)  # Normalize to [-1, 1]
        
        # Pad or truncate to 512 dimensions (CLIP base size)
        while len(embedding) < 512:
            embedding.append(0.0)
        
        return embedding[:512]
    
    def _get_mock_image_embedding(self, image_url: str) -> List[float]:
        """Mock image embedding for fallback"""
        # Simple hash-based mock embedding based on URL
        return self._get_mock_text_embedding(image_url)
    
    async def get_vibe_from_text(self, text: str) -> Dict[str, Any]:
        """Extract vibe/style information from text using CLIP"""
        try:
            # Get text embedding
            embedding = await self.get_text_embedding(text)
            
            # Analyze text for style keywords
            style_keywords = self._extract_style_keywords(text)
            
            return {
                'embedding': embedding,
                'style_keywords': style_keywords,
                'vibe_category': self._categorize_vibe(style_keywords),
                'confidence': 0.8  # Mock confidence score
            }
            
        except Exception as e:
            logger.error(f"Error getting vibe from text: {e}")
            return {
                'embedding': [],
                'style_keywords': [],
                'vibe_category': 'casual',
                'confidence': 0.0
            }
    
    def _extract_style_keywords(self, text: str) -> List[str]:
        """Extract style-related keywords from text"""
        # Define style keyword categories
        style_categories = {
            'casual': ['casual', 'relaxed', 'comfortable', 'everyday', 'simple'],
            'formal': ['formal', 'business', 'professional', 'dressy', 'elegant'],
            'sporty': ['sporty', 'athletic', 'active', 'gym', 'workout'],
            'bohemian': ['boho', 'bohemian', 'flowy', 'ethnic', 'free-spirited'],
            'minimalist': ['minimal', 'simple', 'clean', 'basic', 'understated'],
            'vintage': ['vintage', 'retro', 'classic', 'old-fashioned', 'timeless'],
            'trendy': ['trendy', 'fashionable', 'stylish', 'modern', 'current'],
            'edgy': ['edgy', 'bold', 'dramatic', 'alternative', 'rebellious']
        }
        
        text_lower = text.lower()
        found_keywords = []
        
        for category, keywords in style_categories.items():
            for keyword in keywords:
                if keyword in text_lower:
                    found_keywords.append(keyword)
        
        return list(set(found_keywords))  # Remove duplicates
    
    def _categorize_vibe(self, keywords: List[str]) -> str:
        """Categorize vibe based on keywords"""
        if not keywords:
            return 'casual'
        
        # Simple keyword-based categorization
        keyword_to_category = {
            'formal': 'formal',
            'business': 'formal',
            'professional': 'formal',
            'dressy': 'formal',
            'elegant': 'formal',
            'sporty': 'sporty',
            'athletic': 'sporty',
            'active': 'sporty',
            'boho': 'bohemian',
            'bohemian': 'bohemian',
            'flowy': 'bohemian',
            'minimal': 'minimalist',
            'simple': 'minimalist',
            'clean': 'minimalist',
            'vintage': 'vintage',
            'retro': 'vintage',
            'classic': 'vintage',
            'trendy': 'trendy',
            'stylish': 'trendy',
            'modern': 'trendy',
            'edgy': 'edgy',
            'bold': 'edgy',
            'dramatic': 'edgy'
        }
        
        categories = {}
        for keyword in keywords:
            category = keyword_to_category.get(keyword, 'casual')
            categories[category] = categories.get(category, 0) + 1
        
        # Return category with most matches
        if categories:
            return max(categories, key=categories.get)
        
        return 'casual'


# Global service instance
clip_service = ClipService()
