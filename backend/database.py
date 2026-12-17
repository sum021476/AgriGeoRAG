"""SQLite store for structured yield records and advisory-chunk metadata.

`district` keeps the ORIGINAL source label; `district_canonical` is the current Telangana district name
resolved through backend.geo (e.g. source "Jagitial" -> "Jagtial"; "Warangal urban" -> "Hanumakonda").
Queries match on the canonical name exactly, so "Warangal" never returns "Warangal urban" rows.
"""
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from .config import SQLITE_PATH
from . import geo

YIELD_SCHEMA = """
CREATE TABLE IF NOT EXISTS yield_records(
 id INTEGER PRIMARY KEY AUTOINCREMENT,state TEXT,district TEXT NOT NULL,district_canonical TEXT,crop TEXT NOT NULL,
 year INTEGER NOT NULL,year_label TEXT,season TEXT,yield_value REAL NOT NULL,yield_unit TEXT NOT NULL,
 area REAL,production REAL,source_file TEXT NOT NULL,source_row INTEGER NOT NULL,
 UNIQUE(source_file,source_row));
CREATE INDEX IF NOT EXISTS idx_yield ON yield_records(district_canonical,lower(crop),year);
"""
NDVI_SCHEMA = """
CREATE TABLE IF NOT EXISTS ndvi_records(
 id INTEGER PRIMARY KEY AUTOINCREMENT,district TEXT NOT NULL,district_canonical TEXT,obs_date TEXT NOT NULL,
 year INTEGER NOT NULL,month INTEGER NOT NULL,ndvi REAL NOT NULL,product TEXT,source TEXT,
 source_file TEXT NOT NULL,source_row INTEGER NOT NULL,UNIQUE(source_file,source_row));
CREATE INDEX IF NOT EXISTS idx_ndvi ON ndvi_records(district_canonical,year,month);
"""
CHUNK_SCHEMA = """
CREATE TABLE IF NOT EXISTS document_chunks(
 id INTEGER PRIMARY KEY,text TEXT NOT NULL,source TEXT NOT NULL,page INTEGER,title TEXT,
 language TEXT,district TEXT,crop TEXT,amfu TEXT,districts TEXT,publication_date TEXT,doc_type TEXT NOT NULL);
"""


def _columns(conn, table):
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}


def connect(path=None):
    p = Path(path or SQLITE_PATH)
    p.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(p)
    c.row_factory = sqlite3.Row
    if "yield_records" in {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}:
        if "district_canonical" not in _columns(c, "yield_records"):
            c.execute("ALTER TABLE yield_records RENAME TO yield_records_old")
            c.execute("DROP INDEX IF EXISTS idx_yield")
    c.executescript(YIELD_SCHEMA + CHUNK_SCHEMA + NDVI_SCHEMA)
    for col in ("amfu", "districts"):
        if col not in _columns(c, "document_chunks"):
            c.execute(f"ALTER TABLE document_chunks ADD COLUMN {col} TEXT")
    if "year_label" not in _columns(c, "yield_records"):
        c.execute("ALTER TABLE yield_records ADD COLUMN year_label TEXT")
    return c


@contextmanager
def session(path=None):
    """Connection that commits on success and is always closed (important on Windows file locks)."""
    c = connect(path)
    try:
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()


def replace_yields(rows):
    prepared = []
    for r in rows:
        d = {"state": None, "season": None, "area": None, "production": None, "year_label": None, **r}
        d["year_label"] = str(d["year_label"] or d["year"])
        d["district_canonical"] = d.get("district_canonical") or geo.canonical_district(d["district"])
        prepared.append(d)
    with session() as c:
        c.execute("DELETE FROM yield_records")
        c.executemany("""INSERT OR IGNORE INTO yield_records
          (state,district,district_canonical,crop,year,year_label,season,yield_value,yield_unit,area,production,source_file,source_row)
          VALUES (:state,:district,:district_canonical,:crop,:year,:year_label,:season,:yield_value,:yield_unit,:area,:production,:source_file,:source_row)""",
                      prepared)


def replace_chunks(chunks):
    prepared = []
    for ch in chunks:
        d = {"page": None, "title": None, "language": None, "district": None, "crop": None, "amfu": None,
             "districts": None, "publication_date": None, **ch}
        if isinstance(d["districts"], (list, tuple)):
            d["districts"] = json.dumps(list(d["districts"]), ensure_ascii=False)
        prepared.append(d)
    with session() as c:
        c.execute("DELETE FROM document_chunks")
        c.executemany("""INSERT INTO document_chunks
          (id,text,source,page,title,language,district,crop,amfu,districts,publication_date,doc_type)
          VALUES (:id,:text,:source,:page,:title,:language,:district,:crop,:amfu,:districts,:publication_date,:doc_type)""",
                      prepared)


def replace_ndvi(rows):
    prepared = []
    for r in rows:
        d = {"product": None, "source": None, **r}
        d["district_canonical"] = d.get("district_canonical") or geo.canonical_district(d["district"])
        prepared.append(d)
    with session() as c:
        c.execute("DELETE FROM ndvi_records")
        c.executemany("""INSERT OR IGNORE INTO ndvi_records
          (district,district_canonical,obs_date,year,month,ndvi,product,source,source_file,source_row)
          VALUES (:district,:district_canonical,:obs_date,:year,:month,:ndvi,:product,:source,:source_file,:source_row)""",
                      prepared)


def ndvi_count():
    with session() as c:
        return c.execute("SELECT COUNT(*) FROM ndvi_records").fetchone()[0]


def query_yield(district=None, crop=None, year=None, limit=200):
    clauses, args = [], []
    if district:
        canon = geo.canonical_district(district)
        if canon:
            clauses.append("district_canonical = ?"); args.append(canon)
        else:
            clauses.append("lower(district) = ?"); args.append(str(district).strip().lower())
    if crop:
        clauses.append("lower(crop) LIKE ?"); args.append("%" + str(crop).lower() + "%")
    if year:
        clauses.append("year=?"); args.append(int(year))
    sql = "SELECT * FROM yield_records" + ((" WHERE " + " AND ".join(clauses)) if clauses else "")
    sql += " ORDER BY year DESC, district LIMIT ?"
    args.append(int(limit))
    with session() as c:
        return [dict(x) for x in c.execute(sql, args).fetchall()]


def yield_labels():
    """Distinct agricultural-year labels, oldest first."""
    with session() as c:
        return [r[0] for r in c.execute(
            "SELECT DISTINCT COALESCE(year_label,CAST(year AS TEXT)) FROM yield_records ORDER BY 1")]


def counts():
    with session() as c:
        return (c.execute("SELECT COUNT(*) FROM yield_records").fetchone()[0],
                c.execute("SELECT COUNT(*) FROM document_chunks").fetchone()[0])
