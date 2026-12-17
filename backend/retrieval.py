"""Hybrid dense + BM25 retrieval with district and crop filtering."""
import json
import pickle
import re
import numpy as np
from .config import INDEX_DIR, EMBEDDING_MODEL, RERANKER_MODEL, ENABLE_RERANKER, DENSE_WEIGHT, BM25_WEIGHT
from . import geo, crops
from .hardware import torch_device

def tok(s):
    return re.findall(r"[A-Za-z0-9_]+|[^\x00-\x7F]+", str(s).lower())

def normalize(d):
    if not d: return {}
    lo, hi = min(d.values()), max(d.values())
    return {k: ((v - lo) / (hi - lo) if hi > lo else .5) for k, v in d.items()}

def chunk_districts(c):
    out = set()
    ds = c.get("districts")
    if isinstance(ds, str):
        try: ds = json.loads(ds)
        except ValueError: ds = [x for x in re.split(r"[,;|]", ds) if x.strip()]
    for d in (ds or []):
        out.add((geo.canonical_district(d) or str(d)).strip().casefold())
    for d in re.split(r"[,;/|]", str(c.get("district") or "")):
        if d.strip(): out.add((geo.canonical_district(d) or d).strip().casefold())
    return out

def district_scope(c, district):
    have = chunk_districts(c)
    if not have: return None
    if district.strip().casefold() in have: return "district_verified"
    if have & {"telangana", "statewide"}: return "statewide"
    return None

class HybridRetriever:
    def __init__(self, index_dir=None, embedder=None, reranker=None, load_models=True):
        import faiss
        from rank_bm25 import BM25Okapi
        index_dir = index_dir or INDEX_DIR
        self.index = None; self.chunks = []; self.model = embedder; self.bm25 = None; self.reranker = reranker
        ip, mp, bp = index_dir / "dense.faiss", index_dir / "chunks.json", index_dir / "bm25.pkl"
        if ip.exists() and mp.exists():
            meta_p = index_dir / "meta.json"
            if meta_p.exists():
                built = json.loads(meta_p.read_text(encoding="utf-8")).get("embedding_model")
                if built and built != EMBEDDING_MODEL and embedder is None:
                    raise RuntimeError(f"Index embedding model '{built}' differs from EMBEDDING_MODEL '{EMBEDDING_MODEL}'. Re-run ingest.py.")
            if self.model is None and load_models:
                from sentence_transformers import SentenceTransformer
                self.model = SentenceTransformer(EMBEDDING_MODEL, device=torch_device())
            self.index = faiss.read_index(str(ip))
            self.chunks = json.loads(mp.read_text(encoding="utf-8"))
            if bp.exists():
                with bp.open("rb") as f: self.bm25 = pickle.load(f)
            else:
                self.bm25 = BM25Okapi([tok(x["text"]) for x in self.chunks])
            if self.reranker is None and ENABLE_RERANKER and load_models:
                try:
                    from sentence_transformers import CrossEncoder
                    self.reranker = CrossEncoder(RERANKER_MODEL, device=torch_device())
                except Exception as e:
                    print("Reranker unavailable; continuing without it:", e)

    @property
    def ready(self):
        return self.index is not None and bool(self.chunks)

    def eligible(self, c, district, crop):
        scope = None
        if district:
            scope = district_scope(c, district)
            if scope is None: return False, None
        if crop and not crops.crop_matches(crop, c.get("crop")): return False, None
        return True, scope

    def search(self, q, district=None, crop=None, k=5, mode="hybrid", use_metadata=True, use_bm25=True, use_reranker=True):
        if not self.ready: return []
        if use_metadata:
            district = (geo.canonical_district(district) or district) if district else None
            crop = (crops.canonical_crop(crop) or crop) if crop else None
        v = self.model.encode(["query: " + q], normalize_embeddings=True)
        ds, di = self.index.search(np.asarray(v, dtype="float32"), min(len(self.chunks), max(k * 8, 30)))
        dense = {int(i): float(s) for s, i in zip(ds[0], di[0]) if i >= 0}
        bm = {}
        if use_bm25 and self.bm25:
            raw = self.bm25.get_scores(tok(q))
            bm = {int(i): float(raw[i]) for i in np.argsort(raw)[::-1][:max(k * 8, 30)] if raw[i] > 0}
        dn, bn = normalize(dense), normalize(bm)
        ids = set(dn) if mode == "dense" else (set(dn) | (set(bn) if use_bm25 else set()))
        out = []
        for i in ids:
            c = self.chunks[i]; scope = None
            if use_metadata and (district or crop):
                ok, scope = self.eligible(c, district, crop)
                if not ok: continue
            score = dn.get(i, 0) if mode == "dense" else DENSE_WEIGHT * dn.get(i, 0) + BM25_WEIGHT * bn.get(i, 0)
            out.append({**c, "score": float(score), "dense_score": dn.get(i, 0), "bm25_score": bn.get(i, 0), "evidence_scope": scope})
        out.sort(key=lambda x: x["score"], reverse=True)
        if use_reranker and self.reranker and out:
            cand = out[:max(k * 3, 10)]
            scored = self.reranker.predict([[q, x["text"]] for x in cand])
            for x, s in zip(cand, scored): x["rerank_score"] = float(s)
            cand.sort(key=lambda x: x["rerank_score"], reverse=True); out = cand
        return out[:k]
