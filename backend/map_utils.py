"""Render Telangana district boundaries coloured by stored yield data."""
import json
import folium
from .config import BOUNDARY_DIR
from . import geo

NAME_FIELDS = ("District", "DISTRICT", "DISTRICT_NAME", "district", "dtname", "Census_200", "NAME_2", "name")
METRICS = {"Yield (t/ha)": "yield_value", "Area (ha)": "area", "Production (tonnes)": "production"}


def _load_geojson():
    files = sorted(BOUNDARY_DIR.glob("*.geojson")) + sorted(BOUNDARY_DIR.glob("*.json"))
    for path in files:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("type") == "FeatureCollection" and isinstance(data.get("features"), list) and data["features"]:
                return path, data
        except Exception:
            continue
    return None, None


def _color(frac):
    frac = max(0.0, min(1.0, frac))
    lo, hi = (229, 245, 224), (0, 109, 44)
    return "#%02x%02x%02x" % tuple(int(a + (b - a) * frac) for a, b in zip(lo, hi))


def build_map_html(geo_data, rows=None, metric="yield_value"):
    properties = (geo_data["features"][0].get("properties") or {})
    name_field = next((f for f in NAME_FIELDS if f in properties), None)
    values = {}
    for r in rows or []:
        canon = r.get("district_canonical")
        if canon and r.get(metric) is not None:
            values[canon] = (r[metric], r["district"])
    lo, hi = (min(v for v, _ in values.values()), max(v for v, _ in values.values())) if values else (0, 0)
    unmatched, nodata, matched = [], [], 0
    for feat in geo_data["features"]:
        props = feat.setdefault("properties", {})
        raw = props.get(name_field) if name_field else None
        canon = geo.canonical_district(raw)
        props["_district"] = canon or raw or "unknown"
        if canon in values:
            v, src = values[canon]
            props["_value"] = f"{v:g}"
            props["_source_label"] = src
            props["_frac"] = 0.5 if hi == lo else (v - lo) / (hi - lo)
            matched += 1
        else:
            props["_value"] = "no data"
            props["_source_label"] = "-"
            props["_frac"] = None
            (nodata if canon else unmatched).append(str(raw))
    m = folium.Map(location=[17.8, 79.0], zoom_start=7, tiles="OpenStreetMap", control_scale=True)
    folium.GeoJson(
        geo_data, name="Telangana districts",
        style_function=lambda f: {"fillColor": "#cccccc" if f["properties"].get("_frac") is None else _color(f["properties"]["_frac"]),
                                  "color": "#234a72", "weight": 1.0, "fillOpacity": 0.75},
        highlight_function=lambda f: {"weight": 3, "fillOpacity": 0.9},
        tooltip=folium.GeoJsonTooltip(fields=["_district", "_value", "_source_label"],
                                      aliases=["District:", "Value:", "Source label:"])).add_to(m)
    folium.LayerControl().add_to(m)
    info = {"matched": matched, "no_data_districts": nodata, "unmatched_names": unmatched,
            "range": (lo, hi) if values else None}
    return m._repr_html_(), info


def district_map_html(year_label=None, metric_label="Yield (t/ha)"):
    path, geo_data = _load_geojson()
    if geo_data is None:
        return ("<div style='padding:18px;border:1px solid #aaa;border-radius:8px'>"
                "<b>District boundary GeoJSON not found or invalid.</b> "
                "Run the boundary download and validation step (scripts/fetch_boundaries.py), "
                "then refresh the map.</div>")
    rows = []
    if year_label:
        from .database import session
        with session() as c:
            rows = [dict(r) for r in c.execute(
                "SELECT * FROM yield_records WHERE COALESCE(year_label,CAST(year AS TEXT))=?", (year_label,))]
    html, info = build_map_html(geo_data, rows, METRICS.get(metric_label, "yield_value"))
    note = ""
    if year_label:
        note = f"<p style='font:13px sans-serif'>{metric_label}, {year_label}: {info['matched']} district(s) coloured"
        if info["range"]:
            note += f" (range {info['range'][0]:g} – {info['range'][1]:g})"
        if info["no_data_districts"]:
            note += f". No data in the source for: {', '.join(info['no_data_districts'])}"
        if info["unmatched_names"]:
            note += f". Boundary names not recognised: {', '.join(info['unmatched_names'])}"
        note += ".</p>"
    return html + note
