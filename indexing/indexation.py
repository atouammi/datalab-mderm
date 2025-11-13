import json
from pathlib import Path
from config.settings import INDEXATION_CACHE_FILE, VECTORSTORE_CACHE_FILE
from utils.hashing import chunk_hash, text_hash
from indexing.vector_store import vectorstore

def load_indexation_cache():
    if INDEXATION_CACHE_FILE.exists():
        try:
            with open(INDEXATION_CACHE_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return {"indexed_chunks": [], "total_indexed": 0}
    return {"indexed_chunks": [], "total_indexed": 0}

def save_indexation_cache(cache):
    with open(INDEXATION_CACHE_FILE, 'w', encoding='utf-8') as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)

def index_with_dedup(texts, metas):
    cache = load_indexation_cache()
    indexed_hashes = set(cache.get("indexed_chunks", []))

    new_texts, new_metas, duplicates = [], [], 0
    for t, m in zip(texts, metas):
        h = chunk_hash(t, m)
        if h not in indexed_hashes:
            new_texts.append(t)
            new_metas.append(m)
            indexed_hashes.add(h)
        else:
            duplicates += 1

    if new_texts:
        BATCH = 1000
        for i in range(0, len(new_texts), BATCH):
            vectorstore.add_texts(new_texts[i:i+BATCH], new_metas[i:i+BATCH])
        cache["total_indexed"] = len(indexed_hashes)
        cache["indexed_chunks"] = list(indexed_hashes)
        save_indexation_cache(cache)
    return len(new_texts), duplicates