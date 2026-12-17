"""Advisory PDF text handling: language detection and section splitting with crop / AMFU labels."""
import re
from . import crops

_TE_DIGITS = str.maketrans("౦౧౨౩౪౫౬౭౮౯", "0123456789")
MIN_SECTION_CHARS = 80
_CROP_KEYS = crops.heading_keys()
_OTHER_HEADINGS = {"livestock", "livestock fishery", "fishery", "buffaloes", "buffalo", "cattle", "poultry",
                   "sheep", "sheep and goat", "general advisories", "general advisory", "general", "sms",
                   "weather forecast"}
CROP_HEADINGS = dict(_CROP_KEYS)
_BULLET = r"(?:v|•|\u2022|\u2756|-|–)"
_ALL_HEADINGS = sorted(set(_CROP_KEYS) | _OTHER_HEADINGS, key=len, reverse=True)
_INLINE = re.compile(r"^\s*(" + "|".join(re.escape(h).replace(r"\ ", r"\s+") for h in _ALL_HEADINGS) + r")\s+" + _BULLET + r"\s+(.*)$", re.I)
_AMFU = re.compile(r"^\s*agromet\s+field\s+units?\s*[-–—:]?\s*([a-z]+)\s*$", re.I)


def to_ascii_digits(s: str) -> str:
    return s.translate(_TE_DIGITS)


def detect_language(text):
    devanagari = sum("\u0900" <= ch <= "\u097f" for ch in text)
    telugu = sum("\u0c00" <= ch <= "\u0c7f" for ch in text)
    latin = sum(ch.isascii() and ch.isalpha() for ch in text)
    if telugu > max(devanagari, latin): return "Telugu"
    if devanagari > max(telugu, latin): return "Hindi"
    if latin and not (telugu or devanagari): return "English"
    if latin > max(telugu, devanagari): return "English"
    return None


def _classify(line):
    clean = line.strip().strip("•*-–—: \u2022\u2756").strip()
    key = re.sub(r"[^a-z]+", " ", clean.casefold()).strip()
    m = _AMFU.match(line.strip())
    if m:
        return "amfu", m.group(1).lower(), ""
    if key in _CROP_KEYS and len(clean) <= 30:
        return "crop", _CROP_KEYS[key], ""
    if key in _OTHER_HEADINGS and len(clean) <= 30:
        return "other", None, ""
    m = _INLINE.match(line)
    if m:
        k = re.sub(r"[^a-z]+", " ", m.group(1).casefold()).strip()
        if k in _CROP_KEYS: return "crop", _CROP_KEYS[k], m.group(2)
        return "other", None, m.group(2)
    return None, None, ""


def split_advisory_sections(text, amfu=None):
    sections, crop, cur, cur_amfu = [], None, [], amfu
    def flush():
        body = " ".join(" ".join(cur).split())
        if len(body) >= MIN_SECTION_CHARS:
            sections.append((crop, cur_amfu, body))
    for line in text.splitlines():
        kind, value, rest = _classify(line)
        if kind is None:
            cur.append(line); continue
        flush()
        if kind == "amfu":
            cur_amfu, crop, cur = value, None, []
        elif kind == "crop":
            crop, cur = value, [line]
        else:
            crop, cur = None, [line]
    flush()
    return sections, cur_amfu


def split_crop_sections(text):
    return [(c, b) for c, _, b in split_advisory_sections(text)[0]]
