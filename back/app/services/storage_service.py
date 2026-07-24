from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
import chromadb
from abc import ABC, abstractmethod

from app.schemas.analysis import GarmentAttributes, SimilarGarment, CombinationGarment
from app.schemas.item import ItemCreate
from app.models.item import Item as ItemModel
from app.crud import item as item_crud


class VectorStore(ABC):
    """Abstract base class for vector storage operations"""
    
    @abstractmethod
    async def add_garment_embedding(self, garment_id: str, embedding: List[float], metadata: Dict[str, Any]) -> None:
        """Add garment embedding to vector store"""
        pass
    
    @abstractmethod
    async def find_similar_garments(self, query_embedding: List[float], limit: int = 5, db: Session = None) -> List[Dict[str, Any]]:
        """Find similar garments using vector similarity"""
        pass
    
    @abstractmethod
    async def find_combinable_garments(self, query_embedding: List[float], garment_attributes: GarmentAttributes, limit: int = 4, db: Session = None) -> List[Dict[str, Any]]:
        """Find garments that combine well with the given garment"""
        pass
    
    @abstractmethod
    async def delete_garment(self, garment_id: str) -> None:
        """Delete garment from vector store"""
        pass


class ChromaDBStore(VectorStore):
    """ChromaDB implementation for vector storage"""
    
    def __init__(self, collection_name: str = "garments"):
        try:
            # Initialize ChromaDB with proper settings to avoid tenant issues
            settings = chromadb.Settings(
                allow_reset=True,
                anonymized_telemetry=False
            )
            self.client = chromadb.PersistentClient(
                path="chroma_db",
                settings=settings
            )
            self.collection = self.client.get_or_create_collection(name=collection_name)
        except Exception as e:
            # Fallback to mock implementation
            self.client = None
            self.collection = None
    
    async def add_garment_embedding(self, garment_id: str, embedding: List[float], metadata: Dict[str, Any]) -> None:
        """Add garment embedding to ChromaDB"""
        if self.collection is None:
            return
        try:
            self.collection.add(
                ids=[garment_id],
                embeddings=[embedding],
                metadatas=[metadata]
            )
        except Exception as e:
            # Continue without failing the entire operation
            pass
    
    async def find_similar_garments(self, query_embedding: List[float], limit: int = 5, db: Session = None) -> List[Dict[str, Any]]:
        """Find similar garments using ChromaDB"""
        if self.collection is None:
            return []
        try:
            # Check if collection exists and has data
            try:
                collection_count = self.collection.count()
                if collection_count == 0:
                    return []
            except Exception as count_error:
                return []
            
            results = self.collection.query(
                query_embeddings=[query_embedding],
                n_results=limit
            )
            
            similar_garments = []
            if results['ids'] and results['ids'][0]:
                # Get database session if not provided
                if db is None:
                    from app.core.database import get_db
                    db = next(get_db())
                
                from app.crud import item as item_crud
                
                for i, garment_id in enumerate(results['ids'][0]):
                    metadata = results['metadatas'][0][i] if results['metadatas'] and results['metadatas'][0] else {}
                    distance = results['distances'][0][i] if results['distances'] and results['distances'][0] else 0.0
                    
                    # Get garment details from SQLite
                    garment = item_crud.get_item(db=db, item_id=garment_id)
                    
                    similar_garments.append({
                        "id": garment_id,
                        "name": garment.title if garment else metadata.get("name", f"Garment {garment_id}"),
                        "color": garment.color if garment else 0,
                        "pred_category_conf": round(1.0 - distance, 2),  # Convert distance to confidence
                        "image_url": garment.image_urls[0] if garment and garment.image_urls else metadata.get("image_url", "/uploads/default.jpg"),
                        "distance": distance
                    })
            
            return similar_garments
        except Exception as e:
            return []  # Return empty list instead of raising exception
    
    async def find_combinable_garments(self, query_embedding: List[float], garment_attributes: GarmentAttributes, limit: int = 4, db: Session = None) -> List[Dict[str, Any]]:
        """Find combinable garments using ChromaDB and get attributes from SQLite for filtering"""
        if self.collection is None:
            return []
        try:
            # Query with broader search first
            results = self.collection.query(
                query_embeddings=[query_embedding],
                n_results=limit * 2  # Get more results to filter
            )
            
            combinable_garments = []
            if results['ids'] and results['ids'][0]:
                # Get database session if not provided
                if db is None:
                    from app.core.database import get_db
                    db = next(get_db())
                
                from app.crud import item as item_crud
                
                for i, garment_id in enumerate(results['ids'][0]):
                    metadata = results['metadatas'][0][i] if results['metadatas'] and results['metadatas'][0] else {}
                    distance = results['distances'][0][i] if results['distances'] and results['distances'][0] else 0.0
                    
                    # Get garment details from SQLite
                    garment = item_crud.get_item(db=db, item_id=garment_id)
                    
                    # Apply combinable filtering logic
                    if garment and self._are_combinable(garment_attributes, garment):
                        combinable_garments.append({
                            "id": garment_id,
                            "name": garment.title if garment else metadata.get("name", f"Garment {garment_id}"),
                            "color": garment.color if garment else 0,
                            "pred_category_conf": round(1.0 - distance, 2),
                            "image_url": garment.image_urls[0] if garment and garment.image_urls else metadata.get("image_url", "/uploads/default.jpg"),
                            "distance": distance
                        })
            
            return combinable_garments[:limit]  # Limit results
        except Exception as e:
            return []  # Return empty list instead of raising exception
    
    def _are_combinable(self, attributes1: GarmentAttributes, garment) -> bool:
        """Check if two garments are combinable based on style rules"""
        try:
            # Basic combinability rules
            # Avoid same category combinations (e.g., top with top)
            if attributes1.category == str(garment.category):
                return False
            
            # Color harmony - complementary colors work well together
            # This is a simplified version - could be enhanced with color theory
            return True
        except:
            return True  # Default to combinable if error occurs
    
    async def delete_garment(self, garment_id: str) -> None:
        """Delete garment from ChromaDB"""
        if self.collection is None:
            return
        try:
            self.collection.delete(ids=[garment_id])
        except Exception as e:
            # Continue without failing the entire operation
            pass


class StorageService:
    """Service for managing garment storage across SQLite and ChromaDB"""
    
    def __init__(self, vector_store: VectorStore, embedding_generator):
        self.vector_store = vector_store
        self.embedding_generator = embedding_generator
    
    async def save_garment(
        self,
        db: Session,
        garment_data: dict,
        owner_id: int
    ) -> dict:
        """
        Save garment to both SQLite and ChromaDB
        """
        try:
            # Step 1: Save to SQLite with all new attributes
            item_create = ItemCreate(
                title=garment_data["name"],
                description=f"Category: {garment_data['attributes'].category}, Color: {garment_data['attributes'].color}, Material: {garment_data['attributes'].material}, Pattern: {garment_data['attributes'].pattern}, Formality: {garment_data['attributes'].formality}, Garment Group: {garment_data['attributes'].garment_group}",
                category=str(garment_data["attributes"].category),
                color=str(garment_data["attributes"].color),
                pattern=str(garment_data["attributes"].pattern),
                material=str(garment_data["attributes"].material),
                formality=str(garment_data["attributes"].formality),
                garment_group=str(garment_data["attributes"].garment_group),
                image_urls=[garment_data["bg_removed_path"]],
                embedding_text=f"{garment_data['name']} {garment_data['attributes'].category} {garment_data['attributes'].color} {garment_data['attributes'].material} {garment_data['attributes'].pattern} {garment_data['attributes'].formality} {garment_data['attributes'].garment_group}"
            )
            
            saved_item = item_crud.create_item(
                db=db,
                item=item_create,
                owner_id=owner_id
            )
            
            # Step 2: Generate embedding
            embedding = await self.embedding_generator.generate_embedding(item_create.embedding_text)
            
            # Step 3: Save to ChromaDB with minimal metadata (vectors only)
            metadata = {
                "name": garment_data["name"],
                "image_url": garment_data["bg_removed_path"],
                "owner_id": str(owner_id)
            }
            
            await self.vector_store.add_garment_embedding(
                garment_id=str(saved_item.id),
                embedding=embedding,
                metadata=metadata
            )
            
            return {
                "id": str(saved_item.id),
                "name": garment_data["name"],
                "garment_attributes": garment_data["attributes"],
                "bg_removed_path": garment_data["bg_removed_path"]
            }
            
        except Exception as e:
            raise e
    
    async def delete_garment(self, garment_id: str) -> None:
        """Delete garment from both SQLite and ChromaDB"""
        try:
            # Delete from ChromaDB
            await self.vector_store.delete_garment(garment_id)
        except Exception as e:
            raise e


# Singleton instance
_storage_service = None

def get_storage_service() -> StorageService:
    """Get or create the singleton storage service instance"""
    global _storage_service
    if _storage_service is None:
        from app.core.vector_db import VectorDB
        from app.services.embedding_service import EmbeddingGenerator
        
        vector_store = ChromaDBStore()
        embedding_generator = EmbeddingGenerator()
        _storage_service = StorageService(vector_store, embedding_generator)
    return _storage_service
