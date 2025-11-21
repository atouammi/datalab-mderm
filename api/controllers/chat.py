# FILE: chat_api.py
from dotenv import load_dotenv
import os
import gradio as gr
from typing import List, Optional
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

# === LANGCHAIN IMPORTS ===
from langchain_chroma import Chroma
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnablePassthrough
from langchain_core.prompts import PromptTemplate
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_groq import ChatGroq

# === LOAD ENV ===
load_dotenv()
groq_api_key = os.getenv("API_KEY")

# === INITIALIZE LLM ===
llm = ChatGroq(model="llama-3.3-70b-versatile", api_key=groq_api_key)

# === RAG PROMPT ===
template = ("""You are an assistant specialized in MDERM (Ministère délégué chargé de l'énergie et des ressources minières).
Answer strictly based on the provided context.

Guidelines:
- If the requested information is not in the context, state it clearly and direct the user to the official  website (https://energie.gouv.tg/).
- Provide factual, concise, and well-structured answers.
- Use headings and bullet points where useful.
- Avoid legal interpretation — quote official texts or dates verbatim when available.
- When dates or fees are mentioned, provide exact numbers/dates if they appear in the context.
- Never display internal document IDs such as “Document <uuid>”.

Format:
- If the question is specific → short, factual answer (bullets if useful).
- If the question is broad → provide a comprehensive, structured response (~500 words) with clear sections.

Context: {context}

Question: {question}

Answer:""")

rag_prompt = PromptTemplate.from_template(template)

# === EMBEDDINGS & VECTORSTORE ===
embed_model = HuggingFaceEmbeddings(model_name="mixedbread-ai/mxbai-embed-large-v1")
vectorstore = Chroma(collection_name="dataset_store", embedding_function=embed_model, persist_directory="./")
retriever = vectorstore.as_retriever(search_type="mmr", k=10, fetch_k=50)

# === RAG CHAIN ===
rag_chain = (
    {"context": retriever, "question": RunnablePassthrough()}
    | rag_prompt
    | llm.bind(temperature=0.2, max_tokens=1400, top_p=0.9)
    | StrOutputParser()
)

# === SOURCE FORMATTING ===
def format_sources(docs, max_items=6):
    lines, seen = [], set()
    for d in docs:
        meta = getattr(d, "metadata", {}) or {}
        url = meta.get("source_url") or meta.get("source") or ""
        if not url or url in seen:
            continue
        seen.add(url)
        mime = meta.get("mime") or ("application/pdf" if url.lower().endswith(".pdf") else "text/html")
        page = meta.get("page")
        label = "PDF" if (mime == "application/pdf" or url.lower().endswith(".pdf")) else "HTML"
        if label == "PDF" and page:
            link = f"{url}#page={int(page)}"
            pretty = f"[energie.gouv.tg — {label}, p.{int(page)}]({link})"
        else:
            pretty = f"[energie.gouv.tg — {label}]({url})"
        lines.append(pretty)
        if len(lines) >= max_items:
            break
    return ("\n\n**Sources**\n" + "\n".join(f"{i+1}. {ln}" for i, ln in enumerate(lines))) if lines else ""

# === RESPOND FUNCTION ===
def respond(user_message: str) -> str:
    """
    Retourne la réponse complète pour le message utilisateur.
    Accepté par OpenAI-compatible endpoint.
    """
    # Récupérer les documents pertinents
    try:
        docs = retriever.invoke(user_message)
        if not isinstance(docs, list):
            if isinstance(docs, dict):
                docs = docs.get("documents") or docs.get("results") or docs.get("outputs") or docs.get("items") or []
            else:
                docs = list(docs)
    except Exception:
        try:
            docs = retriever.get_relevant_documents(user_message)
        except Exception:
            docs = []

    # Générer le texte avec le RAG chain
    full_response = "".join(chunk for chunk in rag_chain.stream(user_message))

    # Ajouter les sources
    sources = format_sources(docs)
    if sources:
        full_response = full_response.rstrip() + "\n\n" + sources

    return full_response

# === GRADIO INTERFACE ===
def launch_gradio():
    demo = gr.ChatInterface(
        fn=respond,
        type="messages",
        title="Assistant MDERM",
        save_history=True,
        flagging_mode="manual",
        flagging_options=["Like", "Spam", "Inappropriate", "Other"],
    )
    demo.launch(share=True)

# === FASTAPI INTERFACE ===
app = FastAPI(title="Assistant MDERM API")

class Message(BaseModel):
    role: Optional[str] = "user"
    content: str

class ChatRequest(BaseModel):
    messages: List[Message]

@app.post("/chat")
async def chat_endpoint(request: ChatRequest):
    try:
        user_msg = request.messages[-1].content if request.messages else ""
        response_text = respond(user_msg)
        return {"response": response_text}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# === MAIN ENTRYPOINT ===
if __name__ == "__main__":
    import uvicorn
    import argparse

    parser = argparse.ArgumentParser(description="Assistant MDERM")
    parser.add_argument("--gradio", action="store_true", help="Launch Gradio UI")
    parser.add_argument("--fastapi", action="store_true", help="Launch FastAPI server")
    args = parser.parse_args()

    if args.gradio:
        print("Launching Gradio...")
        launch_gradio()

    if args.fastapi:
        print("Launching FastAPI...")
        uvicorn.run(app, host="0.0.0.0", port=8000)

