"""Evaluate the configured baselines and ablations using independently checked labels.

Metrics without gold labels remain unavailable; this script does not generate paper claims
or make up evaluation results.
"""
import argparse
import json
import time
from pathlib import Path
from backend.rag import AgriGeoRAG, verify_with_gemini, NO_EVIDENCE
from backend.llm import generate
from backend.evaluation import retrieval_metrics, chrf_score, numeric_match, summarize
from backend.config import ROOT

CONFIGS = {
    "E1_no_RAG": dict(use_ndvi=False, mode="no_rag", use_metadata=False, use_bm25=False,
                     use_reranker=False, use_yield_sql=False, evidence_gate=False),
    "E2_dense_RAG": dict(use_ndvi=False, mode="dense", use_metadata=False, use_bm25=False,
                         use_reranker=False, use_yield_sql=False, evidence_gate=False),
    "E3_hybrid_RAG": dict(use_ndvi=False, mode="hybrid", use_metadata=False, use_bm25=True,
                          use_reranker=False, use_yield_sql=False, evidence_gate=False),
    "E4_geo_hybrid": dict(use_ndvi=False, mode="hybrid", use_metadata=True, use_bm25=True,
                          use_reranker=False, use_yield_sql=False, evidence_gate=False),
    "E5_full_DA_MH_RAG": dict(mode="hybrid", use_metadata=True, use_bm25=True,
                              use_reranker=True, use_yield_sql=True, evidence_gate=True),
    "A1_no_district_filter": dict(mode="hybrid", use_metadata=False, use_bm25=True, use_reranker=True),
    "A2_no_BM25": dict(mode="hybrid", use_metadata=True, use_bm25=False, use_reranker=True),
    "A3_no_reranker": dict(mode="hybrid", use_metadata=True, use_bm25=True, use_reranker=False),
    "A4_no_SQL_yield": dict(mode="hybrid", use_metadata=True, use_bm25=True, use_reranker=True,
                            use_yield_sql=False),
    "A6_no_NDVI": dict(mode="hybrid", use_metadata=True, use_bm25=True, use_reranker=True,
                       use_ndvi=False),
    "A5_no_evidence_gate": dict(mode="hybrid", use_metadata=True, use_bm25=True,
                                use_reranker=True, evidence_gate=False),
}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run baselines/ablations; metrics without labels remain empty.")
    default_questions = ROOT / ("questions_final.jsonl" if (ROOT / "questions_final.jsonl").exists()
                                else "questions.jsonl")
    parser.add_argument("questions", nargs="?", default=str(default_questions))
    parser.add_argument("--systems", nargs="*", choices=list(CONFIGS))
    parser.add_argument("--judge", action="store_true",
                        help="Call the automated LLM faithfulness judge (slow; not human evaluation).")
    parser.add_argument("--max-questions", type=int, default=0)
    args = parser.parse_args(argv)
    question_path = Path(args.questions)
    rag, results = AgriGeoRAG(), []
    for line in question_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        question = json.loads(line)
        if args.max_questions and len({row["question_id"] for row in results}) >= args.max_questions:
            break
        for name, config in CONFIGS.items():
            if args.systems and name not in args.systems:
                continue
            start = time.perf_counter()
            if name == "E1_no_RAG":
                try:
                    answer = generate(
                        f"Answer from general knowledge in {question.get('language', 'English')}. State uncertainty.",
                        question["q"])
                except Exception as exc:
                    answer = f"LLM unavailable: {exc}"
                hits = []
            else:
                response = rag.answer(
                    question["q"], question.get("language", "English"), question.get("district"),
                    question.get("crop"), question.get("year"), **config)
                answer, hits = response["answer"], response["sources"]
            latency = (time.perf_counter() - start) * 1000
            keys = [f"{hit['source']}|p{hit.get('page')}".lower() for hit in hits]
            metrics = retrieval_metrics(keys, question.get("relevant_sources", []), 5)
            abstained = answer in NO_EVIDENCE.values()
            judge = (verify_with_gemini(answer, hits) if hits else
                     {"score": None, "label": "Not applicable: no retrieved context"}) if args.judge else {
                         "score": None, "label": "Not run (use --judge)"}
            results.append({
                "question_id": question.get("id", question["q"][:50]), "experiment": name, "answer": answer,
                "latency_ms": round(latency, 2), "retrieved_sources": [hit["source"] for hit in hits],
                "retrieved_keys": keys, "abstained": abstained,
                "abstention_correct": (abstained == (not question["answerable"])) if "answerable" in question else None,
                **metrics,
                "chrf": chrf_score(answer, question.get("reference_answer")) if question.get("reference_answer") else None,
                "numeric_match": numeric_match(answer, question.get("gold_value")),
                "automated_faithfulness_judge": judge,
            })
            print(question["q"][:40], name, round(latency, 1), "ms")
    output = ROOT / "research/results"
    output.mkdir(parents=True, exist_ok=True)
    (output / "experiment_results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    (output / "summary.json").write_text(json.dumps(summarize(results), indent=2), encoding="utf-8")
    print("Saved results. Missing labels produce unavailable metrics, not fabricated scores.")


if __name__ == "__main__":
    main()
