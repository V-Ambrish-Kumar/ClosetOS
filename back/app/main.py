from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.middleware import logging_middleware, error_handler_middleware
from app.core.socketio_handler import sio
from app.api.api_routes import api_router
from app.core.database import engine, get_db
from app.models import Base, User

# Create database tables
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="ClosetOS API",
    description="Backend API for ClosetOS mobile application",
    version="1.0.0",
    openapi_url=f"{settings.API_STR}/openapi.json"
)

# Add custom middleware
app.middleware("http")(logging_middleware)
app.middleware("http")(error_handler_middleware)

# Set up CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API router
app.include_router(api_router, prefix=settings.API_STR)

# Serve static files
app.mount("/garmentImages", StaticFiles(directory="garmentImages"), name="garmentImages")

# Ensure processed uploads directory is properly served
import os
from pathlib import Path

# Create uploads/processed directory if it doesn't exist
processed_dir = Path("uploads/processed")
processed_dir.mkdir(parents=True, exist_ok=True)

@app.get("/")
async def root():
    return {"message": "ClosetOS API is running"}

@app.get("/health")
async def health_check():
    return {"status": "healthy", "version": "1.0.0"}


# Mount Socket.IO app - create combined app
from socketio import ASGIApp
socketio_app = ASGIApp(sio, app, socketio_path="socket.io")

# For running directly
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(socketio_app, host="0.0.0.0", port=8000)

# Export the socketio_app for production deployment
__all__ = ["socketio_app", "app"]
