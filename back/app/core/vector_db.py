import chromadb
from chromadb.config import Settings as ChromaSettings
from app.core.config import settings
from typing import List, Dict, Optional
import uuid


class VectorDB:
    def __init__(self):
        try:
            self.client = chromadb.PersistentClient(
                path=settings.CHROMA_DB_PATH,
                settings=ChromaSettings(
                    anonymized_telemetry=False,
                    allow_reset=True
                )
            )
            self.collection = self.client.get_or_create_collection(
                name=settings.CHROMA_COLLECTION_NAME,
                metadata={"hnsw:space": "cosine"}
            )
        except Exception as e:
            # Fallback to mock implementation
            self.client = None
            self.collection = None
    
    def add_item(self, item_id: str, embedding: List[float], metadata: Dict = None):
        """Add an item to the vector database with CLIP embedding"""
        if self.collection is None:
            return
        if metadata is None:
            metadata = {}
        
        # Convert all metadata values to strings for ChromaDB compatibility
        string_metadata = {k: str(v) if v is not None else "" for k, v in metadata.items()}
        
        try:
            self.collection.add(
                embeddings=[embedding],
                metadatas=[string_metadata] if string_metadata else [{}],
                ids=[item_id]
            )
        except Exception as e:
            # Continue without failing the entire operation
            pass
    
    def update_item(self, item_id: str, embedding: List[float], metadata: Dict = None):
        """Update an item in the vector database with CLIP embedding"""
        if self.collection is None:
            return
        if metadata is None:
            metadata = {}
        
        # Convert all metadata values to strings for ChromaDB compatibility
        string_metadata = {k: str(v) if v is not None else "" for k, v in metadata.items()}
        
        try:
            self.collection.update(
                ids=[item_id],
                embeddings=[embedding],
                metadatas=[string_metadata]
            )
        except Exception as e:
            # Continue without failing the entire operation
            pass
    
    def delete_item(self, item_id: str):
        """Delete an item from the vector database"""
        if self.collection is None:
            return
        try:
            self.collection.delete(ids=[item_id])
        except Exception as e:
            # Continue without failing the entire operation
            pass
    
    def search_similar_items(
        self, 
        query_embedding: List[float], 
        n_results: int = 10,
        where: Dict = None,
        where_document: Dict = None,
        include_distances: bool = True
    ) -> Dict:
        """Search for similar items using CLIP embedding with enhanced filtering"""
        if self.collection is None:
            return {"ids": [], "distances": [], "metadatas": [], "embeddings": []}
        try:
            results = self.collection.query(
                query_embeddings=[query_embedding],
                n_results=n_results,
                where=where,
                where_document=where_document,
                include=["distances", "metadatas", "embeddings"] if include_distances else ["metadatas", "embeddings"]
            )
            return results
        except Exception as e:
            return {"ids": [], "distances": [], "metadatas": [], "embeddings": []}
    
    def search_items_by_text_query(
        self,
        text_query: str,
        clip_service,
        n_results: int = 10,
        user_id: int = None,
        garment_group: str = None,
        exclude_laundry: bool = True
    ) -> Dict:
        """Search items using text query with CLIP encoding and filtering"""
        if self.collection is None:
            return {"ids": [], "distances": [], "metadatas": [], "embeddings": []}
        
        try:
            # Generate text embedding using CLIP
            query_embedding = clip_service.get_text_embedding(text_query)
            if not query_embedding:
                return {"ids": [], "distances": [], "metadatas": [], "embeddings": []}
            
            # Build filter conditions
            where_conditions = {}
            if user_id is not None:
                where_conditions["user_id"] = str(user_id)
            
            if garment_group:
                where_conditions["garment_group"] = garment_group
            
            # Add laundry filter if requested
            if exclude_laundry:
                where_conditions["in_laundry"] = "False"
            
            # Perform semantic search
            results = self.search_similar_items(
                query_embedding=query_embedding,
                n_results=n_results,
                where=where_conditions if where_conditions else None
            )
            
            return results
            
        except Exception as e:
            return {"ids": [], "distances": [], "metadatas": [], "embeddings": []}
    
    def get_item_by_id(self, item_id: str) -> Dict:
        """Get an item by its ID"""
        if self.collection is None:
            return {"ids": [], "metadatas": [], "embeddings": []}
        try:
            results = self.collection.get(ids=[item_id])
            return results
        except Exception as e:
            return {"ids": [], "metadatas": [], "embeddings": []}
    
    def get_all_items(self) -> Dict:
        """Get all items in the collection"""
        if self.collection is None:
            return {"ids": [], "metadatas": [], "embeddings": []}
        try:
            results = self.collection.get()
            return results
        except Exception as e:
            return {"ids": [], "metadatas": [], "embeddings": []}


# Global instance
vector_db = VectorDB()
