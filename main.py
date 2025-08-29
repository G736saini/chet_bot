from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from dotenv import load_dotenv
import os
import sqlite3
import time
import logging
from pathlib import Path

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()
api_key = os.getenv("GOOGLE_API_KEY")

app = FastAPI(title="Gemini Chat Bot", description="A chat interface for Google's Gemini AI")

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Database setup
DB_FILE = "chats.db"

def init_db():
    """Initialize the database with required tables"""
    try:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS chats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_name TEXT NOT NULL,
            timestamp INTEGER NOT NULL
        )""")
        
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id INTEGER NOT NULL,
            sender TEXT NOT NULL,
            text TEXT NOT NULL,
            timestamp INTEGER NOT NULL,
            FOREIGN KEY (chat_id) REFERENCES chats (id) ON DELETE CASCADE
        )""")
        
        conn.commit()
        conn.close()
        logger.info("Database initialized successfully")
        
    except Exception as e:
        logger.error(f"Database initialization failed: {e}")
        raise

# Initialize database
init_db()

# Pydantic models
class PromptRequest(BaseModel):
    chat_id: int
    prompt: str

class NewChatRequest(BaseModel):
    chat_name: str

# Initialize Gemini
chat_model = None
if api_key:
    try:
        from langchain_google_genai import ChatGoogleGenerativeAI
        chat_model = ChatGoogleGenerativeAI(
            model="gemini-1.5-flash",
            google_api_key=api_key,
            temperature=0.7
        )
        logger.info("Gemini AI initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize Gemini: {e}")
else:
    logger.warning("GOOGLE_API_KEY not found. Running in echo mode.")

# Serve the HTML file
@app.get("/", response_class=HTMLResponse)
async def serve_chat_interface():
    """Serve the chat interface"""
    try:
        return FileResponse("index.html")
    except:
        # Fallback HTML
        return HTMLResponse("""
        <!DOCTYPE html>
        <html>
        <head>
            <title>Gemini Chat Bot - Backend Running</title>
            <style>
                body { font-family: Arial, sans-serif; margin: 40px; background: #0f172a; color: #f1f5f9; }
                .container { max-width: 800px; margin: 0 auto; text-align: center; }
                .status { padding: 20px; background: #1e293b; border-radius: 10px; margin: 20px 0; }
            </style>
        </head>
        <body>
            <div class="container">
                <h1>🚀 Backend Server Running</h1>
                <div class="status">
                    <p>API endpoints are available but the frontend file (index.html) was not found.</p>
                    <p>Please make sure index.html is in the same directory as main.py</p>
                </div>
                <p>API Documentation: <a href="/docs" style="color: #667eea;">/docs</a></p>
            </div>
        </body>
        </html>
        """)

@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "timestamp": time.time(),
        "api_key_configured": bool(api_key),
        "gemini_available": chat_model is not None
    }

@app.post("/new_chat")
async def new_chat(req: NewChatRequest):
    """Create a new chat session"""
    try:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        timestamp = int(time.time())
        
        cursor.execute(
            "INSERT INTO chats (chat_name, timestamp) VALUES (?, ?)",
            (req.chat_name, timestamp)
        )
        conn.commit()
        chat_id = cursor.lastrowid
        conn.close()
        
        return {
            "chat_id": chat_id,
            "chat_name": req.chat_name,
            "timestamp": timestamp,
            "message": "Chat created successfully"
        }
        
    except Exception as e:
        logger.error(f"Error creating chat: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to create chat: {str(e)}")

@app.get("/chats")
async def get_chats():
    """Get all chat sessions"""
    try:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute("SELECT id, chat_name, timestamp FROM chats ORDER BY timestamp DESC")
        chats = cursor.fetchall()
        conn.close()
        
        return [{
            "chat_id": chat[0],
            "chat_name": chat[1],
            "timestamp": chat[2]
        } for chat in chats]
        
    except Exception as e:
        logger.error(f"Error fetching chats: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to retrieve chats: {str(e)}")

@app.get("/messages/{chat_id}")
async def get_messages(chat_id: int):
    """Get all messages for a specific chat"""
    try:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        
        # Check if chat exists
        cursor.execute("SELECT id FROM chats WHERE id = ?", (chat_id,))
        if not cursor.fetchone():
            conn.close()
            raise HTTPException(status_code=404, detail="Chat not found")
        
        cursor.execute(
            "SELECT sender, text, timestamp FROM messages WHERE chat_id = ? ORDER BY timestamp ASC",
            (chat_id,)
        )
        messages = cursor.fetchall()
        conn.close()
        
        return [{
            "sender": msg[0],
            "text": msg[1],
            "timestamp": msg[2]
        } for msg in messages]
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching messages: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to retrieve messages: {str(e)}")

@app.post("/ask")
async def ask_question(req: PromptRequest):
    """Send a message and get response"""
    try:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        
        # Check if chat exists
        cursor.execute("SELECT id FROM chats WHERE id = ?", (req.chat_id,))
        if not cursor.fetchone():
            conn.close()
            raise HTTPException(status_code=404, detail="Chat not found")
        
        # Save user message
        user_timestamp = int(time.time())
        cursor.execute(
            "INSERT INTO messages (chat_id, sender, text, timestamp) VALUES (?, ?, ?, ?)",
            (req.chat_id, "user", req.prompt, user_timestamp)
        )
        
        # Generate response
        if chat_model:
            try:
                response = chat_model.invoke(req.prompt)
                answer = response.content
            except Exception as e:
                answer = f"⚠️ Gemini Error: {str(e)}"
        else:
            answer = f"🔊 Echo: {req.prompt} (API key not configured for Gemini AI)"
        
        # Save bot response
        bot_timestamp = int(time.time())
        cursor.execute(
            "INSERT INTO messages (chat_id, sender, text, timestamp) VALUES (?, ?, ?, ?)",
            (req.chat_id, "bot", answer, bot_timestamp)
        )
        
        conn.commit()
        conn.close()
        
        return {"answer": answer}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error processing question: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to process request: {str(e)}")

@app.delete("/chat/{chat_id}")
async def delete_chat(chat_id: int):
    """Delete a chat and all its messages"""
    try:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        
        # Check if chat exists
        cursor.execute("SELECT id FROM chats WHERE id = ?", (chat_id,))
        if not cursor.fetchone():
            conn.close()
            raise HTTPException(status_code=404, detail="Chat not found")
        
        # Delete messages first
        cursor.execute("DELETE FROM messages WHERE chat_id = ?", (chat_id,))
        # Delete chat
        cursor.execute("DELETE FROM chats WHERE id = ?", (chat_id,))
        
        conn.commit()
        conn.close()
        
        return {"message": "Chat deleted successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting chat: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to delete chat: {str(e)}")

@app.post("/clear_chats")
async def clear_all_chats():
    """Clear all chats and messages"""
    try:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM messages")
        cursor.execute("DELETE FROM chats")
        cursor.execute("DELETE FROM sqlite_sequence WHERE name IN ('chats', 'messages')")
        conn.commit()
        conn.close()
        return {"message": "All chats cleared successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to clear chats: {str(e)}")

if __name__ == "__main__":
    import uvicorn
    
    print("=" * 50)
    print("🚀 Starting Gemini Chat Bot Server")
    print("=" * 50)
    print(f"🔑 API Key: {'✅ Configured' if api_key else '❌ Missing'}")
    print(f"🤖 Gemini: {'✅ Available' if chat_model else '❌ Not available'}")
    print(f"📍 Local: http://localhost:8000")
    print(f"📚 Docs: http://localhost:8000/docs")
    print("=" * 50)
    
    uvicorn.run(app, host="0.0.0.0", port=8000)