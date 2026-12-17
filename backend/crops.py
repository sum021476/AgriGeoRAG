"""Crop names: canonical forms with English and Telugu aliases, plus matching rules."""
from .geo import norm

CROPS = {
    "Rice": ["Paddy", "వరి"], "Maize": ["Corn", "మొక్కజొన్న"], "Cotton": ["పత్తి"],
    "Redgram": ["Red gram", "Pigeonpea", "Pigeon pea", "Arhar", "కంది"],
    "Chickpea": ["Bengalgram", "Bengal gram", "శనగ", "సెనగ"],
    "Groundnut": ["Rabi Groundnut", "Peanut", "వేరుశనగ"], "Safflower": ["కుసుమ"],
    "Sunflower": ["పొద్దుతిరుగుడు"], "Sorghum": ["Jowar", "జొన్న"], "Turmeric": ["పసుపు"],
    "Chillies": ["Chilli", "Chili", "Chilies", "Red chilli", "మిరప", "మిర్చి", "మిరపకాయ"],
    "Tomato": ["టమాటా", "టొమాటో"], "Brinjal": ["Eggplant", "వంకాయ"],
    "Bhendi": ["Okra", "Ladies finger", "బెండ", "బెండకాయ"], "Onion": ["ఉల్లి", "ఉల్లిపాయ"],
    "Mango": ["మామిడి"], "Sweet Orange": ["బత్తాయి"], "Sugarcane": ["చెరకు"],
    "Wheat": ["గోధుమ"], "Soybean": ["Soyabean", "సోయాబీన్"], "Vegetables": ["Vegetable", "కూరగాయలు"],
}
VEGETABLE_GROUP = {"Tomato", "Brinjal", "Bhendi", "Onion"}
_ALIAS = None


def _alias_table():
    global _ALIAS
    if _ALIAS is None:
        pairs = [(norm(a), c) for c, al in CROPS.items() for a in [c, *al]]
        _ALIAS = sorted({p for p in pairs if p[0]}, key=lambda p: -len(p[0]))
    return _ALIAS


def canonical_crop(name):
    n = norm(name)
    for a, c in _alias_table():
        if a == n:
            return c
    return None


def heading_keys() -> dict:
    return {a: c for a, c in _alias_table() if a.isascii()}


def find_crops(text) -> list:
    t = " " + norm(text) + " "
    found = []
    for alias, canon in _alias_table():
        pat = f" {alias} " if alias.isascii() else alias
        start = 0
        while True:
            pos = t.find(pat, start)
            if pos < 0:
                break
            found.append((pos, canon))
            lo, hi = (pos + 1, pos + len(pat) - 1) if alias.isascii() else (pos, pos + len(pat))
            t = t[:lo] + "\0" * (hi - lo) + t[hi:]
            start = hi
    out = []
    for _, c in sorted(found):
        if c not in out:
            out.append(c)
    return out


def crop_matches(requested, chunk_crop_field) -> bool:
    import re
    req = canonical_crop(requested) or str(requested).strip()
    for part in re.split(r"[,;/|]", str(chunk_crop_field or "")):
        c = canonical_crop(part) or part.strip()
        if not c:
            continue
        if c.casefold() == req.casefold():
            return True
        if c == "Vegetables" and req in VEGETABLE_GROUP:
            return True
    return False
