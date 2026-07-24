#!/usr/bin/env python3
"""
Main startup script for ClosetOS backend with Socket.IO support
"""
import uvicorn

if __name__ == "__main__":
    print("🚀 Starting ClosetOS backend with Socket.IO support...")
    print("📡 Socket.IO endpoints will be available at /socket.io/")
    print("🌐 API endpoints will be available at /api/v1/")
    print("🏥 Health check available at /health")
    
    uvicorn.run(
        "app.main:socketio_app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info",
        access_log=True
    )
