#!/usr/bin/env python3
"""
Cross-platform startup script for ClosetOS backend
"""
import sys
import os
from pathlib import Path

# Add the backend directory to Python path
backend_dir = Path(__file__).parent
sys.path.insert(0, str(backend_dir))

def main():
    """Main entry point for the application"""
    print("🚀 Starting ClosetOS backend with Socket.IO support...")
    print("📡 Socket.IO endpoints will be available at /socket.io/")
    print("🌐 API endpoints will be available at /api/v1/")
    print("🏥 Health check available at /health")
    
    try:
        import uvicorn
        
        uvicorn.run(
            "app.main:socketio_app",
            host="0.0.0.0",
            port=8000,
            reload=True,
            log_level="info",
            access_log=True
        )
    except ImportError as e:
        print(f"❌ Missing dependencies: {e}")
        print("Please install requirements: pip install -r requirements.txt")
        sys.exit(1)
    except Exception as e:
        print(f"❌ Failed to start server: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
