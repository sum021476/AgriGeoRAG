import re
import pandas as pd
ALIASES={
 "district":["district","district_name","adm_name","admin_name","region","districtname"],
 "crop":["crop","crop_name","commodity","cropname"],
 "year":["year","harvest_year","crop_year","agricultural_year"],
 "year_label":["year_label","year_range","agricultural_year_label"],
 "yield":["yield","yield_t_ha","yield_kg_ha","yield_kg_per_ha","productivity"],
 "season":["season","crop_season"],"area":["area","area_ha","area_hectares"],
 "production":["production","production_t","production_tonnes"],"state":["state","state_name","admin1"],"yield_unit":["yield_unit","yield_units","unit"]}
def norm(s): return re.sub(r"[^a-z0-9]+","",str(s).lower())
def map_columns(columns):
    lookup={norm(c):c for c in columns}; out={}
    for field,aliases in ALIASES.items():
        for alias in aliases:
            if norm(alias) in lookup:
                out[field]=lookup[norm(alias)]; break
    return out
def load_yield_csv(path):
    try: df=pd.read_csv(path,encoding="utf-8-sig")
    except UnicodeDecodeError: df=pd.read_csv(path,encoding="latin-1")
    m=map_columns(df.columns)
    print(f"[{path.name}] detected column mapping: {m}")
    missing=[x for x in ("district","crop","year","yield") if x not in m]
    if missing:
        raise ValueError(f"Missing mappings {missing}; columns={list(df.columns)}. Verify the source schema and edit ALIASES.")
    rows=[]
    for i,r in df.iterrows():
        try: year=int(float(r[m["year"]])); y=float(str(r[m["yield"]]).replace(",",""))
        except (ValueError,TypeError): continue
        if pd.isna(r[m["district"]]) or pd.isna(r[m["crop"]]): continue
        def opt(k):
            c=m.get(k)
            return None if not c or pd.isna(r[c]) else str(r[c]).strip()
        def num(k):
            v=opt(k)
            try: return None if v is None else float(v.replace(",",""))
            except ValueError: return None
        rows.append({"state":opt("state"),"district":str(r[m["district"]]).strip(),
          "crop":str(r[m["crop"]]).strip(),"year":year,"year_label":opt("year_label") or str(year),"season":opt("season"),
          "yield_value":y,"yield_unit":(opt("yield_unit") or ("kg/ha" if "kg" in m["yield"].lower() else ("t/ha" if "t_ha" in m["yield"].lower() else "source_unit_unspecified"))),"area":num("area"),
          "production":num("production"),"source_file":path.name,"source_row":int(i)+2})
    return rows,m
