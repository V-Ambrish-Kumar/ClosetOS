from pydantic import BaseModel, field_validator
from typing import List, Optional, Dict, Any, Union


class ItemAnalysisRequest(BaseModel):
    title: str
    description: Optional[str] = None
    category: Optional[str] = None
    images: Optional[List[str]] = []


class PriceRange(BaseModel):
    min: float
    max: float


class GarmentAttributes(BaseModel):
    category: str
    color: str
    pattern: str
    material: str
    garment_group: str
    formality: str


class SimilarGarment(BaseModel):
    id: str
    name: str
    color: str  # Direct color label
    pred_category_conf: float
    image_url: str


class CombinationGarment(BaseModel):
    id: str
    name: str
    color: str  # Direct color label
    pred_category_conf: float
    image_url: str


class ItemAnalysisResponse(BaseModel):
    suggested_category: Optional[str] = None
    suggested_condition: Optional[str] = None
    estimated_price_range: Optional[PriceRange] = None
    keywords: List[str] = []
    improvement_suggestions: List[str] = []
    confidence_score: float


class GarmentAnalysisResponse(BaseModel):
    id: Optional[str] = None
    name: str
    bgless_image: str
    garment_attributes: GarmentAttributes
    buy_score: int
    usage_score: int = 0
    similar_garments: List[SimilarGarment] = []
    combinational_garments: List[CombinationGarment] = []


class AnalysisResult(BaseModel):
    analysis: ItemAnalysisResponse


class GarmentAnalysisResult(BaseModel):
    result: GarmentAnalysisResponse


class SaveGarmentRequest(BaseModel):
    name: str
    bgless_image: str
    garment_attributes: GarmentAttributes


class SaveGarmentResponse(BaseModel):
    id: str
    name: str
    garment_attributes: GarmentAttributes
    similar_garments: List[SimilarGarment] = []
    combinational_garments: List[CombinationGarment] = []


class EditGarmentRequest(BaseModel):
    name: Optional[str] = None
    attributes: Optional[GarmentAttributes] = None


class GarmentScoreResponse(BaseModel):
    usage_score: int
    buy_recommendation_score: int
    similar_garments_count: int
    combinable_garments_count: int


class SimilarGarmentsResponse(BaseModel):
    similar_garments: List[SimilarGarment]
    count: int


class CombinableGarmentsResponse(BaseModel):
    combinable_garments: List[CombinationGarment]
    count: int
