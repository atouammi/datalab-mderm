#import necessary libraries
from dotenv import load_dotenv
import os
from langchain_chroma import Chroma

from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnablePassthrough
from langchain_core.prompts import PromptTemplate
from langchain_huggingface import HuggingFaceEmbeddings

import gradio as gr



from langchain_groq import ChatGroq


# Load environment variables from .env
load_dotenv()

# Access the API_KEY
groq_api_key = os.getenv("API_KEY")

# Initialize the Groq LLM with the API key

llm = ChatGroq(model="llama-3.3-70b-versatile",api_key=groq_api_key)

# Define the RAG prompt template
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


def format_docs(docs):
    return "\n\n".join(d.page_content for d in docs)




embed_model = HuggingFaceEmbeddings(model_name="mixedbread-ai/mxbai-embed-large-v1")

vectorstore = Chroma(
    collection_name="dataset_store",
    embedding_function=embed_model,
    persist_directory="./",
)


retriever = vectorstore.as_retriever(search_type="mmr", k=10, fetch_k=50)

rag_chain = (
    {"context": retriever, "question": RunnablePassthrough()}
    | rag_prompt
    | llm.bind(temperature=0.2, max_tokens=1400, top_p=0.9)
    | StrOutputParser()
)

#

embed_model = HuggingFaceEmbeddings(model_name="mixedbread-ai/mxbai-embed-large-v1")

vectorstore = Chroma(
    collection_name="dataset_store",
    embedding_function=embed_model,
    persist_directory="./",
)



# === Helper formatage des Sources cliquables ================================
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
# ============================================================================




def respond(messages, history=None):
    user_msg = messages[-1]["content"] if isinstance(messages, list) and messages else str(messages or "")



    try:
        # nouvelle API recommandée
        docs = retriever.invoke(user_msg)
        # certains wrappers retournent un objet non-list (dict, RunnableOutput...), on normalise
        if not isinstance(docs, list):
            # essayer quelques clés possibles
            if isinstance(docs, dict):
                docs = docs.get("documents") or docs.get("results") or docs.get("outputs") or docs.get("items") or []
            else:
                # si c'est un objet LangChain RunnableOutput, le convertir en str/list
                try:
                    docs = list(docs)  # si itérable
                except Exception:
                    docs = []
    except Exception:
        # fallback: ancienne API (encore présente pour le moment)
        try:
            docs = retriever.get_relevant_documents(user_msg)
        except Exception:
            docs = []


    # 2) Stream de la réponse
    partial = ""
    for chunk in rag_chain.stream(user_msg):
        partial += chunk
        yield partial

    # 3) Ajout des Sources cliquables
    sources = format_sources(docs)
    if sources:
        partial = partial.rstrip() + "\n\n" + sources
        yield partial



demo = gr.ChatInterface(
    fn=respond,
    type="messages",
    title="Assistant  dans le secteur d'énergie et des mines au Togo",
    save_history=True,
    flagging_mode="manual",
    flagging_options=["Like", "Spam", "Inappropriate", "Other"],
)

if __name__ == "__main__":
    demo.launch(share=True)

print('ok')



