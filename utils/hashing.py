import hashlib
import json

def url_hash(url: str) -> str:
    return hashlib.md5(url.encode()).hexdigest()

def chunk_hash(text: str, metadata: dict) -> str:
    signature = {
        "text": text[:500],
        "source_url": metadata.get("source_url"),
        "page": metadata.get("page"),
        "chunk_id": metadata.get("chunk_id"),
        "mime": metadata.get("mime")
    }
    sig_str = json.dumps(signature, sort_keys=True)
    return hashlib.sha256(sig_str.encode()).hexdigest()

def text_hash(text: str) -> str:
    return hashlib.sha256(text[:1000].strip().encode('utf-8')).hexdigest()