"""
FILE: app/api.py
Flexible FastAPI endpoint for LLM chatbot
"""

from fastapi import APIRouter, Query, Body
from pydantic import BaseModel
from typing import Optional
from controllers.chat import respond  # your LLM function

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
        return {"query": "", "response": "No question provided."}

    answer = respond(user_question)

    # Ensure we have a string
    if hasattr(answer, "__iter__") and not isinstance(answer, str):
        answer = "".join(answer)

    return ResponseOut(query=user_question, response=answer)
