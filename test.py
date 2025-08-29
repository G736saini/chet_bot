import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Check basic requirements
print("🧪 Testing basic setup...")
print(f"Python version: {os.sys.version}")
print(f"API Key found: {'✅' if os.getenv('GOOGLE_API_KEY') else '❌'}")

# Test basic imports
try:
    from fastapi import FastAPI
    print("✅ FastAPI imported successfully")
except ImportError as e:
    print(f"❌ FastAPI import failed: {e}")

try:
    from langchain_google_genai import ChatGoogleGenerativeAI
    print("✅ LangChain imported successfully")
except ImportError as e:
    print(f"❌ LangChain import failed: {e}")

# Test database
import sqlite3
try:
    conn = sqlite3.connect("test.db")
    conn.close()
    print("✅ SQLite database works")
except Exception as e:
    print(f"❌ Database error: {e}")