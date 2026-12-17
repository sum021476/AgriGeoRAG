"""Telangana district names: current canonical list, source-spelling aliases, and the AMFU district table."""
import re

DISTRICTS = {
    "Adilabad": ["ఆదిలాబాద్"],
    "Bhadradri Kothagudem": ["Bhadradri", "Kothagudem", "భద్రాద్రి కొత్తగూడెం", "కొత్తగూడెం"],
    "Hanumakonda": ["Warangal Urban", "హనుమకొండ"],
    "Hyderabad": ["హైదరాబాద్"],
    "Jagtial": ["Jagitial", "Jagityal", "జగిత్యాల"],
    "Jangaon": ["Jangoan", "Janagaon", "జనగాం", "జనగామ"],
    "Jayashankar Bhupalpally": ["Jayashankar", "Bhupalpally", "Jayashankar Bhupalapalli", "జయశంకర్ భూపాలపల్లి"],
    "Jogulamba Gadwal": ["Jogulamba", "Gadwal", "జోగులాంబ గద్వాల", "గద్వాల"],
    "Kamareddy": ["Kamareddi", "కామారెడ్డి"],
    "Karimnagar": ["కరీంనగర్"],
    "Khammam": ["ఖమ్మం"],
    "Kumuram Bheem Asifabad": ["Komaram Bheem Asifabad", "Komaram Bheem", "Kumuram Bheem", "Asifabad", "కుమురం భీం ఆసిఫాబాద్", "ఆసిఫాబాద్"],
    "Mahabubabad": ["Mahbubabad", "మహబూబాబాద్"],
    "Mahabubnagar": ["Mahbubnagar", "Mahabub Nagar", "మహబూబ్‌నగర్", "మహబూబ్ నగర్"],
    "Mancherial": ["Mancheriyal", "మంచిర్యాల"],
    "Medak": ["మెదక్"],
    "Medchal-Malkajgiri": ["Medchal", "Medchal Malkajgiri", "Medchal-Malkajigiri", "మేడ్చల్ మల్కాజిగిరి", "మేడ్చల్"],
    "Mulugu": ["ములుగు"],
    "Nagarkurnool": ["Nagar Kurnool", "నాగర్‌కర్నూల్", "నాగర్ కర్నూల్"],
    "Nalgonda": ["నల్గొండ"],
    "Narayanpet": ["Narayanapet", "Narayanapeta", "నారాయణపేట"],
    "Nirmal": ["నిర్మల్"],
    "Nizamabad": ["నిజామాబాద్"],
    "Peddapalli": ["Peddapalle", "పెద్దపల్లి"],
    "Rajanna Sircilla": ["Rajanna", "Sircilla", "Siricilla", "రాజన్న సిరిసిల్ల", "సిరిసిల్ల"],
    "Rangareddy": ["Rangareddi", "Ranga Reddy", "రంగారెడ్డి"],
    "Sangareddy": ["Sangareddi", "సంగారెడ్డి"],
    "Siddipet": ["సిద్దిపేట"],
    "Suryapet": ["సూర్యాపేట"],
    "Vikarabad": ["వికారాబాద్"],
    "Wanaparthy": ["వనపర్తి"],
    "Warangal": ["Warangal Rural", "వరంగల్"],
    "Yadadri Bhuvanagiri": ["Yadadri", "Bhuvanagiri", "Yadira Bhuvanagiri", "యాదాద్రి భువనగిరి", "భువనగిరి"],
}

# AMFU labels and districts transcribed from the IMD Telangana bulletin used by this project.
AMFU = {
    "jagtiyal": {
        "label": "AMFU Jagtiyal",
        "districts": ["Adilabad", "Nirmal", "Kumuram Bheem Asifabad", "Mancherial", "Nizamabad", "Kamareddy",
                      "Rajanna Sircilla", "Karimnagar", "Peddapalli", "Mahabubabad", "Jayashankar Bhupalpally",
                      "Bhadradri Kothagudem", "Khammam"]},
    "hyderabad": {
        "label": "AMFU Hyderabad (Rajendra Nagar)",
        "districts": ["Jangaon", "Hanumakonda", "Warangal", "Sangareddy", "Medak", "Siddipet", "Hyderabad",
                      "Rangareddy", "Medchal-Malkajgiri", "Suryapet", "Vikarabad", "Wanaparthy",
                      "Yadadri Bhuvanagiri", "Nalgonda", "Nagarkurnool", "Mahabubnagar", "Jogulamba Gadwal"]},
}


def norm(s) -> str:
    s = str(s or "").lower().replace("\u200c", "").replace("\u200d", "")
    return re.sub(r"[^a-z0-9\u0c00-\u0c7f]+", " ", s).strip()


_ALIAS = None


def _alias_table():
    global _ALIAS
    if _ALIAS is None:
        pairs = [(norm(a), c) for c, al in DISTRICTS.items() for a in [c, *al]]
        _ALIAS = sorted({p for p in pairs if p[0]}, key=lambda p: -len(p[0]))
    return _ALIAS


def canonical_district(name):
    """Exact (normalised) alias lookup; returns the canonical district or None."""
    n = norm(name)
    if not n:
        return None
    for a, c in _alias_table():
        if a == n:
            return c
    return None


def find_districts(text) -> list:
    """Canonical districts mentioned in free text, in order of appearance (longest alias wins)."""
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


def amfu_districts(key):
    info = AMFU.get(str(key or "").lower())
    return list(info["districts"]) if info else None


def amfu_label(key):
    info = AMFU.get(str(key or "").lower())
    return info["label"] if info else None
