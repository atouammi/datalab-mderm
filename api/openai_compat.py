# FILE: openai_compat.py
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
from controllers.chat import rag_chain, retriever, format_sources
from langchain_core.runnables import RunnablePassthrough
import json

router = APIRouter()

class Message(BaseModel):
    role: str
    content: str

class Choice(BaseModel):
    index: int
    message: Message
    finish_reason: str

class Usage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0

class ChatCompletionRequest(BaseModel):
    model: str = "llama-3.3-70b-custom-rag"
    messages: List[Message]
    temperature: Optional[float] = 0.2
    max_tokens: Optional[int] = 1400
    stream: Optional[bool] = False

class ChatCompletionResponse(BaseModel):
    id: str = "chatcmpl-custom"
    object: str = "chat.completion"
    created: int
    model: str
    choices: List[Choice]
    usage: Usage

@router.post("/v1/chat/completions")
async def openai_chat_completion(request: ChatCompletionRequest):
    import time
    start_time = time.time()

    # On ne prend que le dernier message user (comme le fait l'Assistant Nextcloud)
    user_messages = [m for m in request.messages if m.role == "user"]
    if not user_messages:
        raise HTTPException(status_code=400, detail="No user message found")
    
    question = user_messages[-1].content

    # Récupération du contexte (comme dans ton respond())
    try:
        docs = retriever.invoke(question)
        if not isinstance(docs, list):
            docs = []
    except:
        docs = []

    # Génération de la réponse
    if request.stream:
        # Streaming mode (recommandé pour l'Assistant Nextcloud)
        def stream_response():
            partial = ""
            choice = {
                "index": 0,
                "message": {"role": "assistant", "content": ""},
                "finish_reason": None
            }
            for chunk in rag_chain.stream(question):
                partial += chunk
                choice["message"]["content"] = partial
                yield f"data: {json.dumps({'id': 'chatcmpl-custom', 'object': 'chat.completion.chunk', 'created': int(time.time()), 'model': request.model, 'choices': [choice]})}\n\n"
            
            # Ajout des sources à la fin
            sources = format_sources(docs)
            if sources:
                partial += "\n\n" + sources
                choice["message"]["content"] = partial

            choice["finish_reason"] = "stop"
            yield f"data: {json.dumps({'id': 'chatcmpl-custom', 'object': 'chat.completion.chunk', 'created': int(time.time()), 'model': request.model, 'choices': [choice]})}\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(stream_response(), media_type="text/event-stream")
    
    else:
        # Mode non-streaming (plus simple)
        answer = rag_chain.invoke(question)
        sources = format_sources(docs)
        if sources:
            answer += "\n\n" + sources

        return {
            "id": "chatcmpl-custom",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": request.model,
            "choices": [{
                "index": 0,
                "message": {"role": "assistant", "content": answer},
                "finish_reason": "stop"
            }],
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
        }

# Ajouter aussi le endpoint /v1/models (requis par Nextcloud)
@router.get("/v1/models")
async def list_models():
    return {
        "data": [
            {
                "id": "llama-3.3-70b-custom-rag",
                "object": "model",
                "created": 1677610602,
                "owned_by": "custom"
            }
        ],
        "object": "list"
    }