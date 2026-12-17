from pathlib import Path
import os
from dotenv import load_dotenv
ROOT=Path(__file__).resolve().parents[1]
load_dotenv(ROOT/".env")
def path_env(name,default):
    p=Path(os.getenv(name,default))
    return p if p.is_absolute() else ROOT/p
GEMINI_API_KEY=os.getenv("GEMINI_API_KEY","").strip()
GEMINI_MODEL=os.getenv("GEMINI_MODEL","gemini-3.8-flash")
GROQ_API_KEY=os.getenv("GROQ_API_KEY","").strip()
GROQ_MODEL=os.getenv("GROQ_MODEL","openai/gpt-oss-20b")
WHISPER_MODEL=os.getenv("WHISPER_MODEL","base").strip()
LLM_PROVIDER=os.getenv("LLM_PROVIDER","auto").strip().lower()
OLLAMA_BASE_URL=os.getenv("OLLAMA_BASE_URL","http://localhost:11434").strip()
OLLAMA_MODEL=os.getenv("OLLAMA_MODEL","gemma3:4b").strip()
OLLAMA_TIMEOUT=int(os.getenv("OLLAMA_TIMEOUT","240"))
EMBEDDING_MODEL=os.getenv("EMBEDDING_MODEL","intfloat/multilingual-e5-small")
RERANKER_MODEL=os.getenv("RERANKER_MODEL","cross-encoder/mmarco-mMiniLMv2-L12-H384-v1")
ENABLE_RERANKER=os.getenv("ENABLE_RERANKER","true").lower() in {"1","true","yes"}
DENSE_WEIGHT=float(os.getenv("DENSE_WEIGHT","0.55"))
BM25_WEIGHT=float(os.getenv("BM25_WEIGHT","0.45"))
TOP_K=int(os.getenv("TOP_K","5"))
SQLITE_PATH=path_env("SQLITE_PATH","data/processed/agrigeorag.sqlite")
INDEX_DIR=path_env("INDEX_DIR","index")
YIELD_DIR=ROOT/"data/raw/yield"
ADVISORY_DIR=ROOT/"data/raw/advisories"
BOUNDARY_DIR=ROOT/"data/raw/district_boundaries"
