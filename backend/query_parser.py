"""Conservative extraction of structured filters (district, crop, year) from English or Telugu questions.

Names are resolved through backend.geo / backend.crops, so source spellings ("Jagitial"), current names
("Jagtial") and Telugu names all become one canonical value. A mention is used only when unambiguous.
"""
import re
from . import geo, crops
from .advisory_text import to_ascii_digits


def extract_query_filters(question, district=None, crop=None, year=None, districts=(), crops_=(), **legacy):
    """Return (district, crop, year). Explicit arguments win over text; they are normalised too.

    `districts` / `crops` (legacy keyword) may add extra known names; the built-in alias tables always apply.
    """
    extra_crops = legacy.get("crops", crops_)
    q = to_ascii_digits(str(question or ""))
    if district:
        district = geo.canonical_district(district) or str(district).strip()
    else:
        found = geo.find_districts(q)
        if not found:
            for d in districts or ():
                c = geo.canonical_district(d)
                if c and c in geo.find_districts(q):
                    found.append(c)
        district = found[0] if found else None
    if crop:
        crop = crops.canonical_crop(crop) or str(crop).strip()
    else:
        found = crops.find_crops(q)
        if not found:
            for c in extra_crops or ():
                cc = crops.canonical_crop(c)
                if cc and "aggregate" not in str(c).casefold() and cc in crops.find_crops(q):
                    found.append(cc)
        crop = found[0] if found else None
    if year is None:
        years = re.findall(r"(?<!\d)(20\d{2})(?:\s*[-–/]\s*(?:20)?\d{2})?(?!\d)", q)
        if len(set(years)) == 1:
            year = int(years[0])
    return district, crop, year
