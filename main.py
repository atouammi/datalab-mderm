# type: ignore

import json
from scraper.crawler import crawl
from indexing.indexation import index_with_dedup
from config.settings import CONTEXT_DATA_FILE, CONTEXT_META_FILE, REPORT_FILE

def main():
    print("Démarrage du scraping...")
    texts, metas, report, stats = crawl() 

    with open(CONTEXT_DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump(texts, f, ensure_ascii=False, indent=2)
    with open(CONTEXT_META_FILE, 'w', encoding='utf-8') as f:
        json.dump(metas, f, ensure_ascii=False, indent=2)
    with open(REPORT_FILE, 'w', encoding='utf-8') as f:
        f.write('\n'.join(report))

    print(f"\nScraping terminé : {len(texts)} chunks collectés")
    print(f"HTML/PDF: {stats['normal']}, OCR: {stats['ocr']}, Échecs: {stats['fail']}, Cachés: {stats['cached']}")

    if texts:
        print("\nIndexation en cours...")
        added, skipped = index_with_dedup(texts, metas)
        print(f"Indexés: {added}, Doublons évités: {skipped}")

if __name__ == "__main__":
    main()