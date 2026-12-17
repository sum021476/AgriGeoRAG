"""LLM provider routing for Gemini, Groq, and local Ollama."""
from __future__ import annotations
import json, os, time, urllib.error, urllib.request
import httpx
from .config import GEMINI_API_KEY, GEMINI_MODEL, GROQ_API_KEY, GROQ_MODEL, LLM_PROVIDER, OLLAMA_BASE_URL, OLLAMA_MODEL, OLLAMA_TIMEOUT

def _gemini(system_instruction: str, prompt: str, max_tokens: int) -> str:
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=GEMINI_API_KEY)
    response = client.models.generate_content(model=GEMINI_MODEL, contents=prompt,
        config=types.GenerateContentConfig(system_instruction=system_instruction, max_output_tokens=max_tokens, temperature=0.2))
    text = getattr(response, "text", None)
    if not text or not text.strip(): raise RuntimeError("Gemini returned an empty response.")
    return text.strip()

def _groq(system_instruction: str, prompt: str, max_tokens: int) -> str:
    if not GROQ_API_KEY: raise RuntimeError("GROQ_API_KEY is not configured.")
    payload = {"model": GROQ_MODEL, "messages": [{"role": "system", "content": system_instruction}, {"role": "user", "content": prompt}], "temperature": 0.2, "max_tokens": max_tokens}
    headers = {"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json", "Accept": "application/json", "User-Agent": "AgriGeoRAG/1.0 (Colab; Python httpx)"}
    try:
        response = httpx.post("https://api.groq.com/openai/v1/chat/completions", json=payload, headers=headers, timeout=60.0)
        response.raise_for_status(); data = response.json()
    except httpx.HTTPStatusError as exc:
        raise RuntimeError(f"Groq HTTP {exc.response.status_code}: {exc.response.text[:1200]}") from exc
    except httpx.HTTPError as exc:
        raise RuntimeError(f"Groq connection error: {exc}") from exc
    choices = data.get("choices") or []
    text = choices[0].get("message", {}).get("content") if choices else None
    if not text or not text.strip(): raise RuntimeError("Groq returned an empty response.")
    return text.strip()

def _ollama(system_instruction: str, prompt: str, max_tokens: int) -> str:
    base = OLLAMA_BASE_URL.rstrip("/")
    url = base if base.endswith("/api/chat") else base + "/api/chat"
    payload = json.dumps({"model": OLLAMA_MODEL, "messages": [{"role": "system", "content": system_instruction}, {"role": "user", "content": prompt}], "stream": False, "options": {"temperature": 0.2, "num_predict": max_tokens}}, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json; charset=utf-8"}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=OLLAMA_TIMEOUT) as response: data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:1200]
        raise RuntimeError(f"Ollama HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Cannot reach Ollama at {url}; start Ollama and check the local service. Details: {exc}") from exc
    text = (data.get("message") or {}).get("content")
    if not text or not text.strip(): raise RuntimeError("Ollama returned an empty response.")
    return text.strip()

_last_call = 0.0

def _is_rate_limit(exc) -> bool:
    text = str(exc)
    return "429" in text or "RESOURCE_EXHAUSTED" in text or "rate limit" in text.lower()

def _call(fn):
    global _last_call
    gap = float(os.getenv("LLM_MIN_INTERVAL", "0")); retries = int(os.getenv("LLM_RETRIES", "2"))
    for attempt in range(retries + 1):
        wait = gap - (time.time() - _last_call)
        if wait > 0: time.sleep(wait)
        _last_call = time.time()
        try: return fn()
        except Exception as exc:
            if attempt < retries and _is_rate_limit(exc):
                time.sleep(min(60, 10 * (attempt + 1))); continue
            raise

def generate(system_instruction: str, prompt: str, max_tokens: int = 2048) -> str:
    """Generate with Groq first, then optional Gemini, then reachable Ollama."""
    provider = (LLM_PROVIDER or "auto").strip().lower()
    if provider == "ollama": return _ollama(system_instruction, prompt, max_tokens)
    if provider == "gemini":
        if not GEMINI_API_KEY: raise RuntimeError("LLM_PROVIDER=gemini but GEMINI_API_KEY is not configured.")
        return _call(lambda: _gemini(system_instruction, prompt, max_tokens))
    if provider == "groq":
        if not GROQ_API_KEY: raise RuntimeError("LLM_PROVIDER=groq but GROQ_API_KEY is not configured.")
        return _call(lambda: _groq(system_instruction, prompt, max_tokens))
    if provider != "auto": raise RuntimeError(f"Unsupported LLM_PROVIDER={provider!r}. Use auto, groq, gemini, or ollama.")
    errors = []
    if GROQ_API_KEY:
        try: return _call(lambda: _groq(system_instruction, prompt, max_tokens))
        except Exception as exc: errors.append(f"Groq: {exc}")
    else: errors.append("Groq: GROQ_API_KEY is not configured (add it to Colab Secrets).")
    if GEMINI_API_KEY:
        try: return _call(lambda: _gemini(system_instruction, prompt, max_tokens))
        except Exception as exc: errors.append(f"Gemini: {exc}")
    else: errors.append("Gemini: GEMINI_API_KEY is not configured (optional fallback).")
    try: return _ollama(system_instruction, prompt, max_tokens)
    except Exception as exc: errors.append(f"Ollama: {exc}")
    raise RuntimeError("No LLM provider could generate an answer. " + " | ".join(errors))
