import re
import time
from .retrieval import HybridRetriever
from .database import query_yield
from .llm import generate
from .query_parser import extract_query_filters as _extract_query_filters
from . import geo
from .ndvi import wants_ndvi, ndvi_summary, ndvi_block

SYSTEM = """You are AgriGeoRAG, an agricultural information assistant.
Answer in the requested language using only supplied evidence. Do not invent pesticide doses,
fertilizer quantities, dates, yields or causal explanations. Cite document claims as [1], [2].
If evidence is insufficient, say so and suggest checking with the local agricultural extension
officer. Historical yield statistics are observations, not recommendations or causal explanations.
The label "All crops (aggregate)" means a whole-year aggregate across crops; never present it as a
crop-specific yield."""

NO_EVIDENCE = {
    "te": "ఈ ప్రశ్నకు ధృవీకరించిన సమాచారం అందుబాటులో లేదు. స్థానిక వ్యవసాయ అధికారిని సంప్రదించండి.",
    "en": "I could not find verified evidence for this question. Please consult your local agricultural extension officer.",
}

_YIELD_WORDS = re.compile(r"yield|production|productivity|output|hectare|tonne|\\barea\\b|దిగుబడి|ఉత్పత్తి|ఉత్పాదకత|విస్తీర్ణం", re.I)


def wants_yield(question):
    return bool(_YIELD_WORDS.search(str(question or "")))


def _is_telugu(language):
    return str(language).lower().startswith("tel")


def build_context(hits, rows, crop_mismatch=None, district=None, ndvi=None):
    parts = []
    for i, h in enumerate(hits, 1):
        scope = h.get("evidence_scope")
        covers = ""
        if scope == "district_verified" and district:
            unit = h.get("amfu_label") or h.get("amfu") or "the issuing unit"
            covers = f" covers_selected_district={district} (the bulletin's district table lists {district} under {unit})"
        parts.append(f"[{i}] Source={h['source']} page={h.get('page')} unit={h.get('amfu_label') or h.get('amfu')} "
                     f"district={h.get('district') or ''} crop={h.get('crop')} bulletin_date={h.get('publication_date') or 'unknown'} "
                     f"scope={scope}{covers}\\n{h['text']}")
    if rows:
        head = "STRUCTURED SQL YIELD RECORDS (preserve units and values):"
        if crop_mismatch:
            head += (f" NOTE: the yield table has no crop-wise data, so nothing is available for '{crop_mismatch}'. "
                     "The rows below are whole-year ALL-CROPS aggregates and must not be reported as "
                     f"{crop_mismatch}-specific.")
        parts.append(head)
        for r in rows:
            canon = r.get("district_canonical")
            name = r["district"] + (f" (current name: {canon})" if canon and canon != r["district"] else "")
            parts.append(f"state={r.get('state')}; district={name}; coverage={r['crop']}; "
                         f"agricultural_year={r.get('year_label') or r['year']}; season={r['season']}; "
                         f"area={r.get('area')} ha; production={r.get('production')} tonnes; "
                         f"yield={r['yield_value']} {r['yield_unit']}; source={r['source_file']} row={r['source_row']}")
    if ndvi:
        parts.append(ndvi_block(ndvi))
    return "\\n\\n".join(parts) if parts else "NO VERIFIED EVIDENCE."


class AgriGeoRAG:
    def __init__(self, retriever=None):
        self.retriever = retriever if retriever is not None else HybridRetriever()

    def answer(self, question, language="Telugu", district=None, crop=None, year=None, mode="full",
               use_metadata=True, use_bm25=True, use_reranker=True, use_yield_sql=True, evidence_gate=True, k=5,
               use_ndvi=True, llm_generator=None):
        t = time.perf_counter()
        if not question or not question.strip():
            return {"answer": "Enter a question.", "sources": [], "yield_rows": [], "ndvi": None, "latency_ms": 0, "filters": {}}
        district, crop, year = _extract_query_filters(question, district, crop, year)
        filters = {"district": district, "crop": crop, "year": year}
        hits = []
        if self.retriever.ready and mode != "no_rag":
            dense = "dense" if mode == "dense" else "hybrid"
            hits = self.retriever.search(question, district, crop, k, dense, use_metadata, use_bm25, use_reranker)
            if not hits and district and crop and use_metadata:
                general = self.retriever.search(question, None, crop, max(k * 4, 20), dense, True, use_bm25, use_reranker)
                hits = [{**g, "evidence_scope": "general_not_district_verified"} for g in general
                        if not geo_known(g)][:k]
        rows, crop_mismatch = [], None
        if use_yield_sql and (wants_yield(question) or year is not None):
            rows = query_yield(district, crop, year)
            if not rows and crop:
                rows = query_yield(district, None, year)
                crop_mismatch = crop if rows else None
        ndvi = ndvi_summary(district, year) if (use_ndvi and mode != "no_rag" and wants_ndvi(question)) else None
        context = build_context(hits, rows, crop_mismatch, district, ndvi)
        if evidence_gate and mode != "no_rag" and not hits and not rows and not ndvi:
            msg = NO_EVIDENCE["te" if _is_telugu(language) else "en"]
            return {"answer": msg, "sources": [], "yield_rows": [], "ndvi": None, "filters": filters,
                    "latency_ms": round((time.perf_counter() - t) * 1000, 1)}
        prompt = f"""Answer language: {language}
Selected district: {district or 'not specified'}
Selected crop: {crop or 'not specified'}
Year: {year or 'not specified'}
Evidence:
{context}
Question: {question}
Use only supported facts. Do not extrapolate one district's yield to another. Repeat SQL yield value and unit exactly. When area or production is asked, repeat the stored value and unit exactly. Explicitly call yield rows all-crops aggregate statistics, not crop-specific values. For SATELLITE OBSERVATIONS repeat the NDVI numbers and calendar year exactly, call them satellite vegetation-greenness observations (not yield, not crop-specific, not a diagnosis), and do not infer causes.
Cite document passages with [number]. Clearly state when evidence does not answer the question. If a passage has scope=general_not_district_verified, explicitly say it is general guidance and has not been verified for the selected district. If a passage has scope=statewide, say it applies to Telangana generally. Advisories are time-sensitive: always state the bulletin_date of the passage you rely on, and if passages from different dates disagree, prefer the most recent and say so. If a passage has covers_selected_district, it IS the advisory for that district (issued for the district's zone): present it as the district's advisory and name the issuing unit; do not say the evidence lacks the district."""
        try:
            answer = (llm_generator or generate)(SYSTEM, prompt)
        except Exception as e:
            answer = f"LLM providers unavailable: {e}\\nRetrieved evidence is displayed separately; this is not a generated advisory."
        return {"answer": answer, "sources": hits, "yield_rows": rows, "ndvi": ndvi, "filters": filters,
                "latency_ms": round((time.perf_counter() - t) * 1000, 1)}


def geo_known(chunk):
    from .retrieval import chunk_districts
    return bool(chunk_districts(chunk))


def verify_with_gemini(answer, sources):
    if not sources:
        return {"score": None, "label": "Not evaluated: no retrieved evidence"}
    ctx = "\\n\\n".join(s["text"] for s in sources)
    try:
        out = generate("Strict evidence-grounding evaluator. Return JSON with integer score 1-5 and reason. "
                       "This is automated, not human evaluation.", f"Context:\\n{ctx}\\nAnswer:\\n{answer}", 800)
        return {"score": out, "label": "Automated LLM judge; human audit still required"}
    except Exception as e:
        return {"score": None, "label": f"Judge unavailable: {e}"}
