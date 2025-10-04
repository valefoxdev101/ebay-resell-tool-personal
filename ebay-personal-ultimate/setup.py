#!/usr/bin/env python3
"""
Setup Ultimate eBay Personal Tool
"""
import subprocess
import sys
import os

def setup():
    print("🚀 Setting up Ultimate eBay Personal Tool...")
    
    # Create virtual environment
    print("Creating virtual environment...")
    subprocess.run([sys.executable, "-m", "venv", "venv"])
    
    # Activate and install
    if os.name == "nt":  # Windows
        pip = "venv\\Scripts\\pip"
    else:
        pip = "venv/bin/pip"
    
    print("Installing dependencies...")
    subprocess.run([pip, "install", "--upgrade", "pip"])
    subprocess.run([pip, "install", "-r", "requirements.txt"])
    
    print("\n✅ Setup complete!")
    print("\nTo start:")
    print("  source venv/bin/activate  # or venv\\Scripts\\activate on Windows")
    print("  python main.py")

if __name__ == "__main__":
    setup()
