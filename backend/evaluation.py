import math
import re
from sacrebleu.metrics import CHRF


def _hit(retrieved, relevant):
    r, x = str(retrieved).lower(), str(relevant).lower()
    return r == x or r.split("|")[0] == x


def retrieval_metrics(retrieved, relevant, k=5):
    """Precision/Recall/MRR/nDCG@k over deduplicated retrieved keys."""
    relevant = [str(x) for x in (relevant or [])]
    if not relevant:
        return {"precision_at_k": None, "recall_at_k": None, "mrr": None, "ndcg_at_k": None}
    seen, ranked = set(), []
    for r in retrieved:
        if r not in seen:
            seen.add(r)
            ranked.append(r)
    ranked = ranked[:k]
    open_items, gains = list(range(len(relevant))), []
    for r in ranked:
        m = next((i for i in open_items if _hit(r, relevant[i])), None)
        gains.append(0 if m is None else 1)
        if m is not None:
            open_items.remove(m)
    dcg = sum(g / math.log2(i + 2) for i, g in enumerate(gains))
    ideal = sum(1 / math.log2(i + 2) for i in range(min(len(relevant), k)))
    rr = next((1 / (i + 1) for i, g in enumerate(gains) if g), 0.0)
    return {"precision_at_k": sum(gains) / k, "recall_at_k": sum(gains) / len(relevant), "mrr": rr,
            "ndcg_at_k": dcg / ideal if ideal else 0.0}


def chrf_score(hyp, ref):
    return None if not ref else CHRF().sentence_score(hyp, [ref]).score


def numbers_in(text):
    text = str(text or "").translate(str.maketrans("౦౧౨౩౪౫౬౭౮౯", "0123456789"))
    out = []
    for m in re.findall(r"\d[\d,]*(?:\.\d+)?", text):
        try:
            out.append(float(m.replace(",", "")))
        except ValueError:
            pass
    return out


def numeric_match(answer, gold, rel_tol=0.005):
    if gold in (None, ""):
        return None
    g = float(gold)
    return any(abs(n - g) <= max(abs(g) * rel_tol, 0.005) for n in numbers_in(answer))


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 4) if xs else None


def summarize(results):
    """Metrics without labels remain None rather than being imputed."""
    out = {}
    for name in dict.fromkeys(r["experiment"] for r in results):
        rows = [r for r in results if r["experiment"] == name]
        lat = sorted(r["latency_ms"] for r in rows if r.get("latency_ms") is not None)
        num = [r["numeric_match"] for r in rows if r.get("numeric_match") is not None]
        abst = [r["abstention_correct"] for r in rows if r.get("abstention_correct") is not None]
        out[name] = {
            "n": len(rows),
            "precision_at_5": _mean(r.get("precision_at_k") for r in rows),
            "recall_at_5": _mean(r.get("recall_at_k") for r in rows),
            "mrr": _mean(r.get("mrr") for r in rows),
            "ndcg_at_5": _mean(r.get("ndcg_at_k") for r in rows),
            "n_retrieval_labelled": sum(r.get("recall_at_k") is not None for r in rows),
            "chrf": _mean(r.get("chrf") for r in rows),
            "n_chrf": sum(r.get("chrf") is not None for r in rows),
            "numeric_accuracy": round(sum(bool(x) for x in num) / len(num), 4) if num else None,
            "n_numeric": len(num),
            "abstention_accuracy": round(sum(bool(x) for x in abst) / len(abst), 4) if abst else None,
            "n_abstention": len(abst),
            "latency_median_ms": round(lat[len(lat) // 2], 1) if lat else None,
            "latency_mean_ms": _mean(lat)}
    return out
