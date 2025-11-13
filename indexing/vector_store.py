from langchain_chroma import Chroma
from langchain_huggingface import HuggingFaceEmbeddings
from config.settings import EMBEDDING_MODEL, COLLECTION_NAME

embed_model = HuggingFaceEmbeddings(model_name=EMBEDDING_MODEL)

vectorstore = Chroma(
    collection_name=COLLECTION_NAME,
    embedding_function=embed_model,
    persist_directory="./data/chromadb",
)