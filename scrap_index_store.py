import warnings
warnings.filterwarnings('ignore')
import fitz # permet de lire
import glob



# ==================== COLLECTE EN LIGNE ARCEP (HTML + PDF + OCR) — AVEC CACHE ====================
# Imports nécessaires (autonomes)
import os, subprocess, shlex, time, json, re, tempfile, hashlib
from urllib.parse import urljoin, urlparse, urlunparse, urldefrag
from pathlib import Path
import requests
import fitz  # PyMuPDF



























################################################### SCRAPING ###################################################



# ---- Répertoire de stockage ----
DATA_DIR = Path("datascrape")
DATA_DIR.mkdir(parents=True, exist_ok=True)

CACHE_FILE = DATA_DIR / "scraping_cache.json"
CONTEXT_DATA_FILE = DATA_DIR / "context_data.json"
CONTEXT_META_FILE = DATA_DIR / "context_meta.json"
REPORT_FILE = DATA_DIR / "scraping_report.txt"

# ---- Réglages OCR & flow ----
OCR_LANGS = "fra+eng"
MIN_TEXT_CHARS = 400
WINDOW_SIZE = 3

# ---- Fonction OCR ----
def run_ocrmypdf(src: Path, dst: Path) -> tuple[bool, str]:
    cmd = f"ocrmypdf --optimize 0 --force-ocr -l {OCR_LANGS} {shlex.quote(str(src))} {shlex.quote(str(dst))}"
    try:
        out = subprocess.run(cmd, shell=True, capture_output=True, text=True, check=False)
        ok = (out.returncode == 0)
        log = (out.stdout or "") + "\n" + (out.stderr or "")
        return ok, log
    except Exception as e:
        return False, f"Exception: {e}"

# ---- Dépendances parsing HTML ----
try:
    from bs4 import BeautifulSoup
except Exception:
    raise RuntimeError("Installe BeautifulSoup: pip install beautifulsoup4 lxml")

try:
    import trafilatura
    _HAS_TRAFILATURA = True
except Exception:
    _HAS_TRAFILATURA = False

# --- Réglages crawl ---
START_URL = "https://energie.gouv.tg/"
ALLOWED_DOMAIN = "energie.gouv.tg"
MAX_DEPTH = 3
MAX_URLS = 200
CRAWL_DELAY_SEC = 1.0
HTTP_TIMEOUT = 15

# ---- Chunking RAG ----
CHUNK_SIZE = 1200
CHUNK_OVERLAP = 200

def _chunk_text(text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP):
    t = re.sub(r"\s+", " ", text or "").strip()
    if not t:
        return []
    chunks, i, n = [], 0, len(t)
    while i < n:
        j = min(i + chunk_size, n)
        chunks.append(t[i:j])
        if j == n: break
        i = max(0, j - overlap)
    return chunks

# --- Fonction de hash pour identifier les URLs ---
def _url_hash(url: str) -> str:
    return hashlib.md5(url.encode()).hexdigest()

# --- Chargement du cache ---
def load_cache():
    if CACHE_FILE.exists():
        try:
            with open(CACHE_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return {}
    return {}

def save_cache(cache):
    with open(CACHE_FILE, 'w', encoding='utf-8') as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)

# --- Chargement des données existantes ---
def load_existing_data():
    context_data = []
    context_meta = []
    
    if CONTEXT_DATA_FILE.exists():
        try:
            with open(CONTEXT_DATA_FILE, 'r', encoding='utf-8') as f:
                context_data = json.load(f)
        except Exception:
            pass
    
    if CONTEXT_META_FILE.exists():
        try:
            with open(CONTEXT_META_FILE, 'r', encoding='utf-8') as f:
                context_meta = json.load(f)
        except Exception:
            pass
    
    return context_data, context_meta

def save_data(context_data, context_meta, report):
    with open(CONTEXT_DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump(context_data, f, ensure_ascii=False, indent=2)
    
    with open(CONTEXT_META_FILE, 'w', encoding='utf-8') as f:
        json.dump(context_meta, f, ensure_ascii=False, indent=2)
    
    with open(REPORT_FILE, 'w', encoding='utf-8') as f:
        f.write('\n'.join(report))

# --- Stats ---
normal_count = 0
ocr_count = 0
fail_count = 0
cached_count = 0
report = []

# --- Chargement des données existantes ---
context_data, context_meta = load_existing_data()
cache = load_cache()

print(f"📦 Cache chargé : {len(cache)} URLs déjà traitées")
print(f"📦 Données existantes : {len(context_data)} chunks")

# --- Helpers ---
def _canonicalize_url(url: str) -> str:
    url, _frag = urldefrag(url)
    p = urlparse(url)
    scheme = p.scheme.lower() if p.scheme else "https"
    netloc = p.netloc.lower()
    path = re.sub(r"/{2,}", "/", p.path or "/")
    return urlunparse((scheme, netloc, path, "", p.query, ""))

def _is_internal(url: str) -> bool:
    try:
        return urlparse(url).netloc.lower().endswith(ALLOWED_DOMAIN)
    except Exception:
        return False

def _rate_limit():
    time.sleep(CRAWL_DELAY_SEC)

def _extract_html_text(url: str) -> str:
    _rate_limit()
    headers = {"User-Agent": "Mozilla/5.0 (compatible; RAG-ArcepCrawler/1.0)"}
    r = requests.get(url, timeout=HTTP_TIMEOUT, headers=headers)
    r.raise_for_status()
    if "text/html" not in r.headers.get("Content-Type", "").lower() and not url.endswith(".html"):
        return ""
    html = r.text
    if _HAS_TRAFILATURA:
        txt = trafilatura.extract(html, include_comments=False, include_tables=False) or ""
        return txt.strip()
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    return soup.get_text(" ", strip=True)

def _pdf_bytes_to_text_per_page(b: bytes) -> dict:
    pages = {}
    with fitz.open(stream=b, filetype="pdf") as doc:
        for i, page in enumerate(doc, start=1):
            pages[i] = page.get_text() or ""
    return pages

def _extract_pdf_pages(url: str) -> tuple[dict, bool]:
    _rate_limit()
    headers = {"User-Agent": "Mozilla/5.0 (compatible; RAG-ArcepCrawler/1.0)"}
    r = requests.get(url, timeout=HTTP_TIMEOUT, headers=headers)
    r.raise_for_status()
    if "application/pdf" not in r.headers.get("Content-Type", "").lower() and not url.lower().endswith(".pdf"):
        return {}, False
    b = r.content

    used_ocr = False
    try:
        pages = _pdf_bytes_to_text_per_page(b)
    except Exception:
        pages = {}

    total_chars = sum(len(p or "") for p in pages.values())
    if total_chars < max(1, MIN_TEXT_CHARS):
        try:
            with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp_in:
                tmp_in.write(b); tmp_in.flush()
                in_path = Path(tmp_in.name)
            out_path = in_path.with_suffix(".ocr.pdf")
            ok, _log = run_ocrmypdf(in_path, out_path)
            if ok and out_path.exists():
                with open(out_path, "rb") as f:
                    b2 = f.read()
                pages = _pdf_bytes_to_text_per_page(b2)
                used_ocr = True
        except Exception:
            pass
    return pages, used_ocr

# --- Crawl BFS (HTML + PDF) avec cache ---
visited = set()
queue = [(_canonicalize_url(START_URL), 0)]
seen = 0

while queue:
    url, depth = queue.pop(0)
    if url in visited:
        continue
    visited.add(url)

    if depth > MAX_DEPTH or seen >= MAX_URLS:
        break

    # ✅ Vérifier si l'URL est déjà dans le cache
    url_id = _url_hash(url)
    if url_id in cache:
        cached_count += 1
        report.append(f"💾 {url} -> cached (skipped)")
        seen += 1
        
        # Découverte des liens même si en cache (pour HTML)
        if not url.lower().endswith(".pdf"):
            try:
                _rate_limit()
                r = requests.get(url, timeout=HTTP_TIMEOUT, headers={"User-Agent": "Mozilla/5.0"})
                r.raise_for_status()
                s2 = BeautifulSoup(r.text, "lxml")
                for a in s2.find_all("a", href=True):
                    href = a["href"].strip()
                    if not href:
                        continue
                    abs_url = _canonicalize_url(urljoin(url, href))
                    if _is_internal(abs_url) and abs_url not in visited:
                        queue.append((abs_url, depth + 1))
            except Exception:
                pass
        continue

    try:
        if url.lower().endswith(".pdf"):
            pages, used_ocr = _extract_pdf_pages(url)
            if pages:
                total_added = 0
                for pageno, ptext in pages.items():
                    chunks = _chunk_text(ptext)
                    for idx, ch in enumerate(chunks):
                        context_data.append(ch)
                        context_meta.append({
                            "source_url": url,
                            "mime": "application/pdf",
                            "page": int(pageno),
                            "chunk_id": int(idx),
                        })
                        total_added += 1
                
                # ✅ Ajouter au cache
                cache[url_id] = {
                    "url": url,
                    "type": "pdf_ocr" if used_ocr else "pdf",
                    "chunks": total_added,
                    "timestamp": time.time()
                }
                
                if used_ocr:
                    ocr_count += 1
                    report.append(f"✓ {url} -> pdf_ocr, chunks={total_added}")
                else:
                    normal_count += 1
                    report.append(f"✓ {url} -> pdf, chunks={total_added}")
            else:
                fail_count += 1
                report.append(f"❌ {url} -> pdf_failed_no_text")

        else:
            txt = _extract_html_text(url)
            if txt:
                chunks = _chunk_text(txt)
                for idx, ch in enumerate(chunks):
                    context_data.append(ch)
                    context_meta.append({
                        "source_url": url,
                        "mime": "text/html",
                        "page": None,
                        "chunk_id": int(idx),
                    })
                
                # ✅ Ajouter au cache
                cache[url_id] = {
                    "url": url,
                    "type": "html",
                    "chunks": len(chunks),
                    "timestamp": time.time()
                }
                
                normal_count += 1
                report.append(f"✓ {url} -> html, chunks={len(chunks)}")

                # Découverte des liens internes
                try:
                    _rate_limit()
                    r = requests.get(url, timeout=HTTP_TIMEOUT, headers={"User-Agent": "Mozilla/5.0"})
                    r.raise_for_status()
                    s2 = BeautifulSoup(r.text, "lxml")
                    for a in s2.find_all("a", href=True):
                        href = a["href"].strip()
                        if not href:
                            continue
                        abs_url = _canonicalize_url(urljoin(url, href))
                        if _is_internal(abs_url) and abs_url not in visited:
                            queue.append((abs_url, depth + 1))
                except Exception:
                    pass
            else:
                fail_count += 1
                report.append(f"❌ {url} -> html_failed_no_text")

        seen += 1

    except Exception as e:
        fail_count += 1
        report.append(f"❌ {url} -> ERROR: {e}")

# --- Sauvegarde ---
print("\n💾 Sauvegarde des données...")
save_cache(cache)
save_data(context_data, context_meta, report)

print(f"\n✅ Données sauvegardées dans : {DATA_DIR}")

# --- Aperçu & stats ---
print("\n=== Aperçu des contextes (5 derniers ajoutés) ===")
for i, t in enumerate(context_data[-5:], 1):
    print(f"- [{i}] {t[:300]}")

print("\n=== Rapport par ressource (10 derniers) ===")
for r in report[-10:]:
    print(r)

print("\n=== Statistiques de cette exécution ===")
print("URLs en cache (ignorées):", cached_count)
print("Ressources avec texte direct (HTML/PDF):", normal_count)
print("PDF traités via OCR:", ocr_count)
print("Ressources en échec:", fail_count)
print("Total contextes dans la base:", len(context_data))
print(f"\n📁 Fichiers créés :")
print(f"  - {CACHE_FILE}")
print(f"  - {CONTEXT_DATA_FILE}")
print(f"  - {CONTEXT_META_FILE}")
print(f"  - {REPORT_FILE}")



#################################################### INDEXATION ###################################################



# create vector store!
from langchain_chroma import Chroma


## Embedding model!
from langchain_huggingface import HuggingFaceEmbeddings
embed_model = HuggingFaceEmbeddings(model_name="mixedbread-ai/mxbai-embed-large-v1")

vectorstore = Chroma(
    collection_name="dataset_store",
    embedding_function=embed_model,
    persist_directory="./",
)




import math
import json
import hashlib
from pathlib import Path

# === Configuration des chemins ===

INDEXATION_CACHE_FILE = DATA_DIR / "indexation_cache.json"

# === Fonctions de gestion du cache d'indexation ===
def load_indexation_cache():
    """Charge le cache des chunks déjà indexés"""
    if INDEXATION_CACHE_FILE.exists():
        try:
            with open(INDEXATION_CACHE_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            print(f"[warn] Erreur chargement cache indexation: {e}")
            return {"indexed_chunks": [], "total_indexed": 0}
    return {"indexed_chunks": [], "total_indexed": 0}

def save_indexation_cache(cache):
    """Sauvegarde le cache d'indexation"""
    try:
        with open(INDEXATION_CACHE_FILE, 'w', encoding='utf-8') as f:
            json.dump(cache, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[warn] Erreur sauvegarde cache indexation: {e}")

def compute_chunk_hash(text: str, metadata: dict) -> str:
    """
    Calcule un hash unique pour un chunk basé sur son contenu et ses métadonnées.
    Cela permet d'identifier précisément si un chunk a déjà été indexé.
    """
    # Créer une signature unique du chunk
    chunk_signature = {
        "text": text[:500],  # Premiers 500 caractères pour la signature
        "source_url": metadata.get("source_url"),
        "page": metadata.get("page"),
        "chunk_id": metadata.get("chunk_id"),
        "mime": metadata.get("mime")
    }
    signature_str = json.dumps(chunk_signature, sort_keys=True)
    return hashlib.sha256(signature_str.encode()).hexdigest()

def filter_new_chunks(texts: list, metas: list, indexed_hashes: set) -> tuple[list, list, int]:
    """
    Filtre les chunks pour ne garder que ceux qui ne sont pas déjà indexés.
    Retourne: (nouveaux_textes, nouvelles_metas, nombre_de_doublons_évités)
    """
    new_texts = []
    new_metas = []
    duplicates_count = 0
    
    for text, meta in zip(texts, metas):
        chunk_hash = compute_chunk_hash(text, meta)
        if chunk_hash not in indexed_hashes:
            new_texts.append(text)
            new_metas.append(meta)
            indexed_hashes.add(chunk_hash)
        else:
            duplicates_count += 1
    
    return new_texts, new_metas, duplicates_count

# === Indexation RAG avec cache (évite double indexation) ===
if not context_data:
    print("[info] Aucun chunk à indexer (context_data vide).")
else:
    if len(context_meta) != len(context_data):
        raise ValueError(f"Mismatch: {len(context_meta)} metadatas vs {len(context_data)} texts")

    # 📦 Charger le cache d'indexation
    indexation_cache = load_indexation_cache()
    indexed_hashes = set(indexation_cache.get("indexed_chunks", []))
    
    print(f"[info] Cache chargé : {len(indexed_hashes)} chunks déjà indexés")
    
    # 🔍 Filtrer les chunks pour éviter les doublons
    new_texts, new_metas, duplicates = filter_new_chunks(
        context_data, 
        context_meta, 
        indexed_hashes
    )
    
    print(f"[info] Chunks à indexer : {len(new_texts)} nouveaux / {duplicates} doublons évités")
    
    if not new_texts:
        print("[info] ✅ Tous les chunks sont déjà indexés. Aucune indexation nécessaire.")
    else:
        # 📊 Indexation par batch des nouveaux chunks uniquement
        BATCH = 1000
        total = len(new_texts)
        total_indexed = 0
        
        for i in range(0, total, BATCH):
            j = min(i + BATCH, total)
            texts_batch = new_texts[i:j]
            metas_batch = new_metas[i:j]
            
            try:
                vectorstore.add_texts(texts=texts_batch, metadatas=metas_batch)
                total_indexed += len(texts_batch)
                print(f"[ok] Indexé {i+1}-{j} / {total} (nouveaux chunks)")
            except Exception as e:
                print(f"[warn] Lot {i}-{j} échec: {e}")
        
        # 💾 Mettre à jour et sauvegarder le cache
        indexation_cache["total_indexed"] = indexation_cache.get("total_indexed", 0) + total_indexed
        indexation_cache["indexed_chunks"] = list(indexed_hashes)
        save_indexation_cache(indexation_cache)
        
        print(f"[done] ✅ Indexation terminée.")
        print(f"       • Nouveaux chunks indexés : {total_indexed}")
        print(f"       • Doublons évités : {duplicates}")
        print(f"       • Total dans la base : {indexation_cache['total_indexed']}")
        print(f"       • Cache sauvegardé : {INDEXATION_CACHE_FILE}")




        ################################## STORE SCRAP INDEX METADATA ##################################


        # add data to vector nstore

import json
import hashlib
from pathlib import Path

# === Configuration des chemins ===

VECTORSTORE_CACHE_FILE = DATA_DIR / "vectorstore_cache.json"

# === Fonctions de gestion du cache vectorstore ===
def load_vectorstore_cache():
    """Charge le cache des textes déjà ajoutés au vectorstore"""
    if VECTORSTORE_CACHE_FILE.exists():
        try:
            with open(VECTORSTORE_CACHE_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            print(f"[warn] Erreur chargement cache vectorstore: {e}")
            return {"indexed_hashes": set(), "total_texts": 0}
    return {"indexed_hashes": set(), "total_texts": 0}

def save_vectorstore_cache(cache):
    """Sauvegarde le cache du vectorstore"""
    try:
        # Convertir le set en list pour la sérialisation JSON
        cache_to_save = {
            "indexed_hashes": list(cache["indexed_hashes"]),
            "total_texts": cache["total_texts"]
        }
        with open(VECTORSTORE_CACHE_FILE, 'w', encoding='utf-8') as f:
            json.dump(cache_to_save, f, ensure_ascii=False, indent=2)
        print(f"[info] 💾 Cache vectorstore sauvegardé : {VECTORSTORE_CACHE_FILE}")
    except Exception as e:
        print(f"[warn] Erreur sauvegarde cache vectorstore: {e}")

def compute_text_hash(text: str) -> str:
    """
    Calcule un hash SHA256 d'un texte pour identifier les doublons.
    Utilise les 1000 premiers caractères pour une signature robuste.
    """
    signature = text[:1000].strip()
    return hashlib.sha256(signature.encode('utf-8')).hexdigest()

def filter_new_texts(texts: list, existing_hashes: set) -> tuple[list, set, int]:
    """
    Filtre les textes pour ne garder que ceux qui ne sont pas déjà dans le vectorstore.
    Retourne: (nouveaux_textes, nouveaux_hashes, nombre_de_doublons)
    """
    new_texts = []
    new_hashes = set()
    duplicates_count = 0
    
    for text in texts:
        text_hash = compute_text_hash(text)
        
        if text_hash not in existing_hashes:
            new_texts.append(text)
            new_hashes.add(text_hash)
        else:
            duplicates_count += 1
    
    return new_texts, new_hashes, duplicates_count

# === Ajout au vectorstore avec cache anti-doublon ===
if not context_data:
    print("[info] Aucune donnée à ajouter au vectorstore (context_data vide).")
else:
    print(f"[info] 📊 Préparation de {len(context_data)} textes pour le vectorstore...")
    
    # 📦 Charger le cache existant
    cache = load_vectorstore_cache()
    existing_hashes = set(cache.get("indexed_hashes", []))
    
    print(f"[info] 📦 Cache chargé : {len(existing_hashes)} textes déjà indexés")
    
    # 🔍 Filtrer les textes pour éviter les doublons
    new_texts, new_hashes, duplicates = filter_new_texts(context_data, existing_hashes)
    
    print(f"[info] 🔍 Analyse terminée :")
    print(f"       • Nouveaux textes : {len(new_texts)}")
    print(f"       • Doublons détectés : {duplicates}")
    
    if not new_texts:
        print("[info] ✅ Tous les textes sont déjà dans le vectorstore. Aucun ajout nécessaire.")
    else:
        try:
            print(f"[info] 🚀 Ajout de {len(new_texts)} nouveaux textes au vectorstore...")
            
            # Ajouter les nouveaux textes au vectorstore
            vectorstore.add_texts(new_texts)
            
            # Mettre à jour le cache
            existing_hashes.update(new_hashes)
            cache["indexed_hashes"] = existing_hashes
            cache["total_texts"] = len(existing_hashes)
            
            # Sauvegarder le cache
            save_vectorstore_cache(cache)
            
            print(f"[done] ✅ Ajout au vectorstore terminé avec succès !")
            print(f"       • Textes ajoutés : {len(new_texts)}")
            print(f"       • Doublons évités : {duplicates}")
            print(f"       • Total dans vectorstore : {cache['total_texts']}")
            
        except Exception as e:
            print(f"[error] ❌ Erreur lors de l'ajout au vectorstore : {e}")
            raise


# === VERSION ALTERNATIVE AVEC BATCHING (pour gros volumes) ===
# Décommenter cette section si vous avez beaucoup de textes (> 10 000)


if not context_data:
    print("[info] Aucune donnée à ajouter au vectorstore (context_data vide).")
else:
    print(f"[info] 📊 Préparation de {len(context_data)} textes pour le vectorstore...")
    
    # 📦 Charger le cache existant
    cache = load_vectorstore_cache()
    existing_hashes = set(cache.get("indexed_hashes", []))
    
    print(f"[info] 📦 Cache chargé : {len(existing_hashes)} textes déjà indexés")
    
    # 🔍 Filtrer les textes pour éviter les doublons
    new_texts, new_hashes, duplicates = filter_new_texts(context_data, existing_hashes)
    
    print(f"[info] 🔍 Analyse terminée :")
    print(f"       • Nouveaux textes : {len(new_texts)}")
    print(f"       • Doublons détectés : {duplicates}")
    
    if not new_texts:
        print("[info] ✅ Tous les textes sont déjà dans le vectorstore. Aucun ajout nécessaire.")
    else:
        try:
            # Ajout par batch pour de gros volumes
            BATCH_SIZE = 1000
            total = len(new_texts)
            all_new_hashes = set()
            
            for i in range(0, total, BATCH_SIZE):
                j = min(i + BATCH_SIZE, total)
                batch_texts = new_texts[i:j]
                
                print(f"[info] 🚀 Ajout batch {i+1}-{j} / {total}...")
                vectorstore.add_texts(batch_texts)
                
                # Collecter les hashes du batch
                for text in batch_texts:
                    all_new_hashes.add(compute_text_hash(text))
            
            # Mettre à jour le cache
            existing_hashes.update(all_new_hashes)
            cache["indexed_hashes"] = existing_hashes
            cache["total_texts"] = len(existing_hashes)
            
            # Sauvegarder le cache
            save_vectorstore_cache(cache)
            
            print(f"[done] ✅ Ajout au vectorstore terminé avec succès !")
            print(f"       • Textes ajoutés : {len(new_texts)}")
            print(f"       • Doublons évités : {duplicates}")
            print(f"       • Total dans vectorstore : {cache['total_texts']}")
            
        except Exception as e:
            print(f"[error] ❌ Erreur lors de l'ajout au vectorstore : {e}")
            raise