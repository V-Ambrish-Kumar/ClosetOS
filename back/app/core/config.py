from pydantic_settings import BaseSettings
from typing import List, Optional
import os
from pathlib import Path


class Settings(BaseSettings):
    # API
    API_STR: str = "/api"
    PROJECT_NAME: str = "ClosetOS API"
    
    # Database
    DATABASE_URL: str = "sqlite:///./closetos.db"
    
    # JWT
    SECRET_KEY: str = "your-secret-key-here"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = (60*24)*30  # 30 days for security
    
    # ChromaDB
    CHROMA_DB_PATH: str = "./chroma_db"
    CHROMA_COLLECTION_NAME: str = "items"
    
    # File Upload - use cross-platform paths
    UPLOAD_DIR: str = "./uploads"
    TEMP_UPLOAD_DIR: str = "./temp_uploads"
    MODELS_DIR: str = "./models"
    MAX_FILE_SIZE: int = 10485760  # 10MB
    
    # CORS
    ALLOWED_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://10.196.123.202:19006",  # Expo web
        "exp://10.196.123.202:8081",    # Expo Go mobile
        "http://10.196.123.202:8000",   # Backend itself
        "*"  # Allow all origins for development
    ]
    
    # Environment
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    
    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()

# Create directories if they don't exist - use cross-platform paths
for dir_path in [settings.UPLOAD_DIR, settings.CHROMA_DB_PATH, settings.TEMP_UPLOAD_DIR, settings.MODELS_DIR]:
    Path(dir_path).mkdir(parents=True, exist_ok=True)
