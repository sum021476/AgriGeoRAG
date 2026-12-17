"""District-level NDVI observations as a structured evidence source.

The supplied NDVI CSV's original satellite mission and preprocessing provenance are not verified.
Values are therefore treated as supplementary NDVI-labelled vegetation observations, not crop-specific
yield or standalone agronomic advice. A separate optional MODIS fetch utility is documented separately.
"""
import re
import pandas as pd
from .database import session
from . import geo

ALIASES = {
    "district": ["district", "district_name", "dtname", "adm_name", "region"],
    "date": ["date", "obs_date", "calendar_date", "time", "datetime"],
    "ndvi": ["ndvi", "ndvi_mean", "mean", "value"],
    "product": ["product"],
    "source": ["source"],
}
VALID = (-0.2, 1.0)
WANTS_NDVI = re.compile(r"ndvi|vegetation|greenness|satellite|remote sensing|crop (?:health|vigou?r|condition)|"
                        r"పచ్చదనం|వృక్ష|ఉపగ్రహ|ఎన్\u200c?డీ?వీ?ఐ", re.I)
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def wants_ndvi(question) -> bool:
    return bool(WANTS_NDVI.search(str(question or "")))


def _norm(s):
    return re.sub(r"[^a-z0-9]+", "", str(s).lower())


def map_columns(columns):
    lookup = {_norm(c): c for c in columns}
    out = {}
    for field, names in ALIASES.items():
        for n in names:
            if _norm(n) in lookup:
                out[field] = lookup[_norm(n)]
                break
    return out


def load_ndvi_csv(path):
    """Load normalized district/date/NDVI rows and return rows plus a validation report."""
    try:
        df = pd.read_csv(path, encoding="utf-8-sig")
    except UnicodeDecodeError:
        df = pd.read_csv(path, encoding="latin-1")
    m = map_columns(df.columns)
    missing = [k for k in ("district", "date", "ndvi") if k not in m]
    if missing:
        raise ValueError(f"{path.name}: missing {missing}; columns={list(df.columns)}")
    vals = pd.to_numeric(df[m["ndvi"]], errors="coerce")
    report = {"file": path.name, "rows_in": len(df), "rescaled": False}
    if vals.abs().max() > 1.5:
        vals = vals * 0.0001
        report["rescaled"] = True
        print(f"[{path.name}] NDVI values look like raw MODIS integers: multiplied by 0.0001.")
    dates = pd.to_datetime(df[m["date"]], errors="coerce")
    keep = vals.between(*VALID) & dates.notna() & df[m["district"]].notna()
    report["dropped_invalid"] = int((~keep).sum())
    rows = []
    for i in df.index[keep]:
        d = dates[i]
        rows.append({"district": str(df.at[i, m["district"]]).strip(), "obs_date": d.strftime("%Y-%m-%d"),
                     "year": int(d.year), "month": int(d.month), "ndvi": round(float(vals[i]), 4),
                     "product": str(df.at[i, m["product"]]) if "product" in m and pd.notna(df.at[i, m["product"]]) else None,
                     "source": str(df.at[i, m["source"]]) if "source" in m and pd.notna(df.at[i, m["source"]]) else None,
                     "source_file": path.name, "source_row": int(i) + 2})
    report["rows_kept"] = len(rows)
    report["unrecognised_districts"] = sorted({r["district"] for r in rows if not geo.canonical_district(r["district"])})
    return rows, report


def ndvi_summary(district=None, year=None):
    """Return deterministic SQL summaries, or None if no NDVI records match."""
    canon = (geo.canonical_district(district) or district) if district else None
    with session() as c:
        if not c.execute("SELECT 1 FROM ndvi_records LIMIT 1").fetchone():
            return None
        if year is None:
            if canon:
                r = c.execute("SELECT MAX(year) FROM ndvi_records WHERE district_canonical=?", (canon,)).fetchone()
            else:
                r = c.execute("SELECT MAX(year) FROM ndvi_records").fetchone()
            year = r[0]
        if year is None:
            return None
        if canon:
            rows = c.execute("""SELECT month, AVG(ndvi) mean, MAX(ndvi) peak, COUNT(*) n FROM ndvi_records
                                WHERE district_canonical=? AND year=? GROUP BY month ORDER BY month""", (canon, year)).fetchall()
            if not rows:
                return None
            prev = {r["month"]: r["mean"] for r in c.execute(
                """SELECT month, AVG(ndvi) mean FROM ndvi_records WHERE district_canonical=? AND year=? GROUP BY month""",
                (canon, year - 1))}
            peak = c.execute("""SELECT obs_date, ndvi FROM ndvi_records WHERE district_canonical=? AND year=?
                                ORDER BY ndvi DESC LIMIT 1""", (canon, year)).fetchone()
            ann = c.execute("SELECT AVG(ndvi), COUNT(*) FROM ndvi_records WHERE district_canonical=? AND year=?",
                            (canon, year)).fetchone()
            src = c.execute("SELECT DISTINCT product, source, source_file FROM ndvi_records WHERE district_canonical=? LIMIT 3",
                            (canon,)).fetchall()
            return {"scope": "district", "district": canon, "year": year, "annual_mean": ann[0], "n_obs": ann[1],
                    "peak_date": peak["obs_date"], "peak_ndvi": peak["ndvi"],
                    "months": [{"month": r["month"], "mean": r["mean"], "n": r["n"],
                                "prev_year_mean": prev.get(r["month"])} for r in rows],
                    "sources": [dict(x) for x in src]}
        rows = c.execute("""SELECT COALESCE(district_canonical, district) d, AVG(ndvi) mean, MAX(ndvi) peak, COUNT(*) n
                            FROM ndvi_records WHERE year=? GROUP BY d ORDER BY mean DESC""", (year,)).fetchall()
        if not rows:
            return None
        return {"scope": "state", "year": year, "districts": [dict(r) for r in rows]}


def ndvi_block(summary) -> str:
    """Build evidence context without making agronomic or crop-specific claims."""
    if not summary:
        return ""
    head = ("NDVI-LABELLED VEGETATION OBSERVATIONS (supplementary historical vegetation-index information; "
            "the supplied source's satellite mission and preprocessing are unverified; NOT a crop yield, "
            "crop-specific measure, diagnosis or recommendation. Report values exactly as given):")
    lines = [head]
    if summary["scope"] == "district":
        src = "; ".join(f"{s.get('product') or 'NDVI'} ({s.get('source') or s.get('source_file')})" for s in summary["sources"])
        lines.append(f"district={summary['district']}; calendar_year={summary['year']}; observations={summary['n_obs']}; "
                     f"annual_mean_ndvi={summary['annual_mean']:.3f}; peak_ndvi={summary['peak_ndvi']:.3f} on {summary['peak_date']}; source_label={src}")
        for m in summary["months"]:
            prev = "" if m["prev_year_mean"] is None else f"; same_month_prev_year={m['prev_year_mean']:.3f}; change={m['mean'] - m['prev_year_mean']:+.3f}"
            lines.append(f"{MONTHS[m['month'] - 1]} {summary['year']}: mean_ndvi={m['mean']:.3f} (n={m['n']}){prev}")
    else:
        lines.append(f"calendar_year={summary['year']}; per-district mean and peak NDVI:")
        for d in summary["districts"]:
            lines.append(f"{d['d']}: mean_ndvi={d['mean']:.3f}; peak_ndvi={d['peak']:.3f}; n={d['n']}")
    return "\n".join(lines)
