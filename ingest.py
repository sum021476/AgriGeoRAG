"""Ingest permitted CSV and advisory PDF sources into SQLite and retrieval indexes.

  python ingest.py --check              validate files without writing
  python ingest.py                      load yield/NDVI records and rebuild advisory indexes
  python ingest.py --advisories-only    rebuild advisory chunks/indexes without modifying yields
"""
import argparse
import csv
import json
import pickle
import re
from backend.config import YIELD_DIR, ADVISORY_DIR, INDEX_DIR, EMBEDDING_MODEL, ROOT
from backend.data_loader import load_yield_csv
from backend.advisory_text import split_advisory_sections, detect_language
from backend import geo, crops


def load_advisory_metadata():
    metadata = {}
    meta_file = ADVISORY_DIR / "advisories_metadata.csv"
    if meta_file.exists():
        with meta_file.open(encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                source = (row.get("source_file") or "").strip()
                if source and not source.startswith("#"):
                    metadata[source] = row
    return metadata


def extract_pdfs(report=None):
    from pypdf import PdfReader
    output, metadata = [], load_advisory_metadata()
    for pdf_path in sorted(ADVISORY_DIR.glob("*.pdf")):
        info = {"file": pdf_path.name, "pages": 0, "pages_without_text": 0, "chunks": 0, "by_crop": {}}
        try:
            meta, amfu = metadata.get(pdf_path.name, {}), None
            for page_no, page in enumerate(PdfReader(str(pdf_path)).pages, 1):
                info["pages"] += 1
                raw = page.extract_text() or ""
                if len(raw.strip()) < 80:
                    info["pages_without_text"] += 1
                    continue
                sections, amfu = split_advisory_sections(raw, amfu)
                for section_crop, section_amfu, section_text in sections:
                    for start in range(0, len(section_text), 940):
                        piece = section_text[start:start + 1100]
                        if len(piece) < 100:
                            continue
                        sidecar_crop = crops.canonical_crop(meta.get("crop")) or meta.get("crop") or None
                        crop = sidecar_crop or section_crop
                        output.append({
                            "text": piece, "source": pdf_path.name, "page": page_no, "title": pdf_path.stem,
                            "language": meta.get("language") or detect_language(piece),
                            "district": meta.get("district") or None, "crop": crop, "amfu": section_amfu,
                            "amfu_label": geo.amfu_label(section_amfu), "districts": geo.amfu_districts(section_amfu),
                            "publication_date": meta.get("publication_date") or None, "doc_type": "advisory"
                        })
                        info["chunks"] += 1
                        label = crop or "(general)"
                        info["by_crop"][label] = info["by_crop"].get(label, 0) + 1
        except Exception as exc:
            print("PDF skipped", pdf_path.name, exc)
        if report is not None:
            report.append(info)
    return output


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="Validate available sources without writing.")
    parser.add_argument("--advisories-only", action="store_true",
                        help="Rebuild advisory chunks and indexes without modifying yield records.")
    args = parser.parse_args(argv)
    csvs, pdfs = sorted(YIELD_DIR.glob("*.csv")), sorted(ADVISORY_DIR.glob("*.pdf"))
    print(f"Found {len(csvs)} yield CSV(s), {len(pdfs)} advisory PDF(s).")

    yields = []
    if not args.advisories_only:
        for csv_path in csvs:
            try:
                rows, _mapping = load_yield_csv(csv_path)
                yields.extend(rows)
                unknown = sorted({r["district"] for r in rows if not geo.canonical_district(r["district"])})
                print(f"{csv_path.name}: {len(rows)} rows" +
                      (f"; unrecognised district names: {unknown}" if unknown else ""))
            except Exception as exc:
                print("CSV ERROR", csv_path.name, exc)

    ndvi_rows, ndvi_dir = [], ROOT / "data/raw/ndvi"
    if not args.advisories_only:
        from backend.ndvi import load_ndvi_csv
        for csv_path in sorted(ndvi_dir.glob("*.csv")):
            try:
                rows, report = load_ndvi_csv(csv_path)
                ndvi_rows.extend(rows)
                print(f"{csv_path.name}: {report['rows_kept']} NDVI rows kept, "
                      f"{report['dropped_invalid']} dropped")
            except Exception as exc:
                print("NDVI CSV ERROR", csv_path.name, exc)

    report, chunks = [], extract_pdfs()
    # Recreate detailed per-file extraction report for a concise dry-run summary.
    for pdf_path in pdfs:
        file_report = []
        _ = extract_pdfs(file_report) if False else None
    if args.check:
        print(f"Validated yield rows: {len(yields)}; NDVI rows: {len(ndvi_rows)}; advisory chunks: {len(chunks)}.")
        print("Check complete; no files written.")
        return

    from backend.database import replace_yields, replace_chunks
    if not args.advisories_only:
        replace_yields(yields)
        if ndvi_rows:
            from backend.database import replace_ndvi
            replace_ndvi(ndvi_rows)
            print(f"{len(ndvi_rows)} NDVI rows stored.")
    replace_chunks([{"id": i, **chunk} for i, chunk in enumerate(chunks)])
    INDEX_DIR.mkdir(parents=True, exist_ok=True)
    if not chunks:
        print(f"SQLite yield rows stored: {len(yields)}. No PDF text indexed; add permitted advisory PDFs.")
        return

    import numpy as np
    import faiss
    from sentence_transformers import SentenceTransformer
    from backend.hardware import torch_device
    from rank_bm25 import BM25Okapi

    device = torch_device()
    model = SentenceTransformer(EMBEDDING_MODEL, device=device)
    vectors = model.encode(["passage: " + chunk["text"] for chunk in chunks],
                           normalize_embeddings=True, batch_size=32, show_progress_bar=True)
    index = faiss.IndexFlatIP(vectors.shape[1])
    index.add(np.asarray(vectors, dtype="float32"))
    faiss.write_index(index, str(INDEX_DIR / "dense.faiss"))
    (INDEX_DIR / "chunks.json").write_text(json.dumps(chunks, ensure_ascii=False, indent=2), encoding="utf-8")
    (INDEX_DIR / "meta.json").write_text(
        json.dumps({"embedding_model": EMBEDDING_MODEL, "chunks": len(chunks)}, indent=2), encoding="utf-8")
    corpus = [re.findall(r"[A-Za-z0-9_]+|[^\x00-\x7F]+", chunk["text"].lower()) for chunk in chunks]
    with (INDEX_DIR / "bm25.pkl").open("wb") as handle:
        pickle.dump(BM25Okapi(corpus), handle)
    print(("Yield table left unchanged; " if args.advisories_only else f"{len(yields)} yield rows stored; ")
          + f"{len(chunks)} advisory chunks indexed.")


if __name__ == "__main__":
    main()
