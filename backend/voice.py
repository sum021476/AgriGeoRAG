"""Voice helpers for browser-recognized Telugu/English transcripts and optional gTTS."""
import re
import tempfile
from pathlib import Path

MAX_SPOKEN_CHARS = 900

class VoiceError(RuntimeError):
    """An actionable error in the voice pipeline."""

def detect_script_language(text):
    """Return Telugu when the transcript is predominantly Telugu script."""
    letters = [ch for ch in str(text or "") if ch.isalpha()]
    telugu = sum("\u0c00" <= ch <= "\u0c7f" for ch in letters)
    return "Telugu" if letters and telugu / len(letters) > 0.3 else "English"

def clean_for_speech(text):
    """Remove markdown, citation markers and URLs so the voice reads naturally; keep it short."""
    t = re.sub(r"\[(?:\d+(?:\s*,\s*\d+)*)\]", "", str(text or ""))
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"[*_`#>|]+", "", t)
    t = re.sub(r"(?m)^\s*[-•▪◦]\s+", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) > MAX_SPOKEN_CHARS:
        cut = max(t.rfind(". ", 0, MAX_SPOKEN_CHARS), t.rfind("। ", 0, MAX_SPOKEN_CHARS))
        t = t[:cut + 1] if cut > 200 else t[:MAX_SPOKEN_CHARS]
    return t

def speak(text, language="English", out_dir=None):
    """Convert answer text to MP3 using gTTS (requires internet access)."""
    spoken = clean_for_speech(text)
    if not spoken:
        raise VoiceError("Nothing to read aloud.")
    lang = "te" if str(language).lower().startswith("tel") else "en"
    try:
        from gtts import gTTS
        out = Path(tempfile.mkdtemp(dir=out_dir)) / "answer.mp3"
        gTTS(text=spoken, lang=lang, timeout=(5, 15)).save(str(out))
        return str(out)
    except ImportError as exc:
        raise VoiceError("gTTS is not installed. Run: pip install gTTS") from exc
    except Exception as exc:
        raise VoiceError(f"Text-to-speech failed (needs internet access): {exc}") from exc
