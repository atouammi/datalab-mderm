"""
FILE: app/api.py
Flexible FastAPI endpoint for LLM chatbot
"""

from fastapi import APIRouter, Query, Body
from pydantic import BaseModel
from typing import Optional
from controllers.chat import respond  # votre fonction LLM

router = APIRouter()


class ResponseOut(BaseModel):
    query: str
    response: str


class RequestIn(BaseModel):
    question: str


# LLM chatbot endpoint
@router.post("/chat", response_model=ResponseOut, status_code=200)
async def chat_endpoint(
    question: Optional[str] = Query(None, description="User question as query param"),
    payload: Optional[RequestIn] = Body(None, description="User question as JSON body")
):
    user_question = payload.question if payload and payload.question else question

    if not user_question:
        return ResponseOut(query="", response="No question provided.")

    try:
        # CORRECTION : Appel direct avec le string, pas de liste ni de boucle
        answer = respond(user_question)
        
        return ResponseOut(query=user_question, response=answer)
        
    except Exception as e:
        return ResponseOut(
            query=user_question, 
            response=f"Erreur lors du traitement de votre question: {str(e)}"
        )


# Endpoint de santé
@router.get("/health")
async def health_check():
    return {"status": "healthy", "service": "chat_api"}