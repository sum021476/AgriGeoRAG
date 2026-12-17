"""Download and validate the Telangana district GeoJSON used by the map.

Check source provenance, licence and boundary vintage before redistribution or official use.
The output is for research visualisation, not legal/cadastral use.
"""
from pathlib import Path
import json
import sys
import urllib.request

# Make "python scripts/fetch_boundaries.py" work from the repository root.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.config import BOUNDARY_DIR

URL = "https://huggingface.co/datasets/ixrbhii/indian-shapefiles/resolve/main/STATES/TELANGANA/TELANGANA_DISTRICTS.geojson"


def fetch():
    BOUNDARY_DIR.mkdir(parents=True, exist_ok=True)
    target = BOUNDARY_DIR / "telangana_districts.geojson"
    request = urllib.request.Request(URL, headers={"User-Agent": "AgriGeoRAG/1.0"})
    with urllib.request.urlopen(request, timeout=60) as response:
        payload = response.read()
    data = json.loads(payload.decode("utf-8"))
    features = data.get("features") if data.get("type") == "FeatureCollection" else None
    if not isinstance(features, list) or len(features) != 33:
        raise ValueError(f"Expected 33 Telangana district features; received {len(features or [])}.")
    for feature in features:
        props = feature.get("properties") or {}
        geom = feature.get("geometry") or {}
        if not props.get("dtname") or geom.get("type") not in {"Polygon", "MultiPolygon"}:
            raise ValueError("GeoJSON contains a feature without dtname or a district polygon.")
    target.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return target, len(features)


if __name__ == "__main__":
    path, count = fetch()
    print(f"Saved {path}; {count} district polygons.")
