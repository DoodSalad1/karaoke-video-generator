#!/usr/bin/env python3
"""
Startup script for the Karaoke Web App.
Checks dependencies and launches the web application.
"""

import sys
import subprocess
import pkg_resources
import os
from pathlib import Path

def check_dependencies():
    """Check if required dependencies are installed."""
    required = []
    with open('requirements.txt', 'r') as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith('#'):
                # Extract package name (before any version specifiers)
                package_name = line.split('>=')[0].split('==')[0].split('<')[0].split('>')[0]
                required.append(package_name)
    
    missing = []
    for package in required:
        try:
            pkg_resources.get_distribution(package)
        except pkg_resources.DistributionNotFound:
            missing.append(package)
    
    return missing

def install_dependencies():
    """Install missing dependencies."""
    print("🔧 Installing dependencies...")
    try:
        subprocess.check_call([sys.executable, '-m', 'pip', 'install', '-r', 'requirements.txt'])
        print("✅ Dependencies installed successfully!")
        return True
    except subprocess.CalledProcessError as e:
        print(f"❌ Failed to install dependencies: {e}")
        return False

def main():
    """Main startup function."""
    print("🎤 Karaoke Video Generator Web App")
    print("=" * 50)
    
    # Check Python version
    if sys.version_info < (3, 8):
        print("❌ Python 3.8 or higher is required")
        sys.exit(1)
    
    print(f"✅ Python {sys.version.split()[0]} detected")
    
    # Create necessary directories
    Path("uploads").mkdir(exist_ok=True)
    Path("output").mkdir(exist_ok=True)
    Path("static").mkdir(exist_ok=True)
    Path("temp_audio").mkdir(exist_ok=True)
    
    # Check dependencies
    print("🔍 Checking dependencies...")
    missing = check_dependencies()
    
    if missing:
        print(f"📦 Missing packages: {', '.join(missing)}")
        print("🚨 Some dependencies are missing!")
        print("⚡ You can install them with: pip install -r requirements.txt")
        
        response = input("📥 Would you like to install them now? (y/n): ").lower().strip()
        if response == 'y' or response == 'yes':
            if not install_dependencies():
                sys.exit(1)
        else:
            print("❌ Cannot start without dependencies. Exiting...")
            sys.exit(1)
    else:
        print("✅ All dependencies are installed!")
    
    # Check FFmpeg
    print("🎬 Checking FFmpeg...")
    try:
        result = subprocess.run(['ffmpeg', '-version'], capture_output=True, text=True, timeout=5)
        if result.returncode == 0:
            print("✅ FFmpeg is available")
        else:
            print("⚠️  FFmpeg may not be working properly")
    except (subprocess.TimeoutExpired, FileNotFoundError):
        print("❌ FFmpeg not found!")
        print("📥 Please install FFmpeg and add it to your PATH")
        print("🔗 Download from: https://ffmpeg.org/download.html")
        
        response = input("🚀 Continue anyway? (y/n): ").lower().strip()
        if response != 'y' and response != 'yes':
            sys.exit(1)
    
    # Import and run the web app
    print("\n🚀 Starting web server...")
    print("🌐 Web interface will be available at: http://localhost:8000")
    print("📋 API documentation at: http://localhost:8000/docs")
    print("⏹️  Press Ctrl+C to stop the server")
    print()
    
    try:
        # Import the web app
        import uvicorn
        from web_app import app
        
        # Start the server
        uvicorn.run(
            app, 
            host="0.0.0.0", 
            port=8000, 
            log_level="info"
        )
        
    except ImportError as e:
        print(f"❌ Import error: {e}")
        print("🔧 Try installing dependencies with: pip install -r requirements.txt")
        sys.exit(1)
    except KeyboardInterrupt:
        print("\n⏹️  Server stopped by user")
    except Exception as e:
        print(f"❌ Error starting server: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()