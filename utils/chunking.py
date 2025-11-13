import re
from config.settings import CHUNK_SIZE, CHUNK_OVERLAP

def chunk_text(text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP):
    t = re.sub(r"\s+", " ", text or "").strip()
    if not t:
        return []
    chunks, i, n = [], 0, len(t)
    while i < n:
        j = min(i + chunk_size, n)
        chunks.append(t[i:j])
        if j == n:
            break
        i = max(0, j - overlap)
    return chunks