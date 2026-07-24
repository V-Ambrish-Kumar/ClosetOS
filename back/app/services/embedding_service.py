"""Embedding generation service using CLIP for text embeddings"""
from typing import List
import numpy as np
import torch

class EmbeddingGenerator:
    """Generate embeddings for text using CLIP"""
    
    def __init__(self):
        self.clip_model = None
        self._init_clip()
    
    def _init_clip(self):
        """Initialize CLIP model for text embeddings"""
        try:
            import clip
            device = "cuda" if torch.cuda.is_available() else "cpu"
            self.clip_model, _ = clip.load("ViT-B/32", device=device, jit=False)
        except Exception as e:
            self.clip_model = None
    
    async def generate_embedding(self, text: str) -> List[float]:
        """Generate embedding vector for text"""
        if self.clip_model is None:
            # Fallback: return random embedding if CLIP not available
            return np.random.randn(512).tolist()
        
        try:
            import clip
            device = next(self.clip_model.parameters()).device
            
            # Tokenize and encode text
            text_tokens = clip.tokenize([text]).to(device)
            
            with torch.no_grad():
                text_features = self.clip_model.encode_text(text_tokens)
                # Normalize
                text_features = text_features / text_features.norm(dim=-1, keepdim=True)
            
            embedding = text_features.cpu().numpy().flatten().tolist()
            return embedding
            
        except Exception as e:
            # Fallback to random embedding
            return np.random.randn(512).tolist()
