"""
Company Intel — Launcher
Double-click this file or run: python run.py
"""
import os
import sys
import webbrowser
import subprocess

APP_DIR = os.path.dirname(os.path.abspath(__file__))
os.chdir(APP_DIR)

# Ensure flask is installed
try:
    import flask
except ImportError:
    print("Installing Flask...")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "flask", "-q"])
    print("Flask installed.\n")

print("=" * 56)
print("  Company Intel - Company & Position Intelligence")
print("=" * 56)
print(f"  URL: http://127.0.0.1:5000")
print("  Press Ctrl+C to stop")
print("=" * 56)
print()

# Open browser
webbrowser.open("http://127.0.0.1:5000")

# Start Flask app
from app import app
app.run(debug=False, host="0.0.0.0", port=5000)
