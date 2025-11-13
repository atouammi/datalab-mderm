from pathlib import Path

# === Chemins ===
BASE_DIR = Path(__file__).parent.parent
DATA_DIR = BASE_DIR / "data" / "database"
DATA_DIR.mkdir(parents=True, exist_ok=True)

# === Fichiers ===
CACHE_FILE = DATA_DIR / "scraping_cache.json"
CONTEXT_DATA_FILE = DATA_DIR / "context_data.json"
CONTEXT_META_FILE = DATA_DIR / "context_meta.json"
REPORT_FILE = DATA_DIR / "scraping_report.txt"
INDEXATION_CACHE_FILE = DATA_DIR / "indexation_cache.json"
VECTORSTORE_CACHE_FILE = DATA_DIR / "vectorstore_cache.json"

# === Scraping ===
START_URL = "https://energie.gouv.tg/"
ALLOWED_DOMAIN = "energie.gouv.tg"
MAX_DEPTH = 3
MAX_URLS = 200
CRAWL_DELAY_SEC = 1.0
HTTP_TIMEOUT = 15

# === OCR & Texte ===
OCR_LANGS = "fra+eng"
MIN_TEXT_CHARS = 400

# === Chunking ===
CHUNK_SIZE = 1200
CHUNK_OVERLAP = 200

# === Embedding ===
EMBEDDING_MODEL = "mixedbread-ai/mxbai-embed-large-v1"
COLLECTION_NAME = "dataset_store"