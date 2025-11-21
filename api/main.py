# FastAPI project scaffold
# Files included below separated by clear headers. Save each section to the filename shown.

"""
FILE: app/main.py
"""
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import logging
import time
import uuid
from pydantic import BaseModel
from typing import List, Optional

from api import router as api_router
from config import settings
from controllers.chat import respond  # IMPORTATION IMPORTANTE !

logger = logging.getLogger("uvicorn.error")

app = FastAPI(title=settings.PROJECT_NAME, version=settings.PROJECT_VERSION)

# CORS
app.add_middleware(
    CORSMiddleware,
    #allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# include routers
app.include_router(api_router, prefix="/api")

# ===== OPENAI COMPATIBILITY =====
class OpenAIMessage(BaseModel):
    role: str
    content: str

class OpenAIRequest(BaseModel):
    model: str
    messages: List[OpenAIMessage]
    max_tokens: Optional[int] = 1000

@app.post("/v1/chat/completions")
async def openai_compatible_chat(request: OpenAIRequest):
    """Endpoint compatible OpenAI pour NextCloud"""
    user_message = next((m.content for m in request.messages if m.role == "user"), None)
    if not user_message:
        raise HTTPException(status_code=400, detail="No user message found")
    
    try:
        response_text = respond(user_message)
        return {
            "id": f"chatcmpl-{uuid.uuid4().hex}",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": request.model,
            "choices": [
                {
                    "index": 0,
                    "message": {
                        "role": "assistant", 
                        "content": response_text
                    },
                    "finish_reason": "stop"
                }
            ],
            "usage": {
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/v1/models")
async def get_models():
    return {
        "object": "list",
        "data": [
            {
                "id": "merm-llm",
                "object": "model",
                "created": int(time.time()),
                "owned_by": "merm-togo"
            }
        ]
    }

@app.on_event("startup")
async def startup_event():
    logger.info("Starting up...")

@app.on_event("shutdown")
async def shutdown_event():
    logger.info("Shutting down...")

@app.get("/", tags=["root"])
async def read_root():
    return {"ok": True, "project": settings.PROJECT_NAME}
