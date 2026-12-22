"""Bronze -> silver. Reads the raw files untouched, writes clean tables to DuckDB and a data-quality report.

Raw inputs (data/bronze, never edited): the regulator's open-data workbook and an OpenStreetMap schools extract.
Personal data (principal names, phones, emails) is dropped here; it is not needed.
"""
import json, math, re, difflib
from pathlib import Path
import numpy as np
import pandas as pd
import duckdb

ROOT = Path(__file__).resolve().parent.parent
BRONZE = ROOT / "data" / "bronze"
XLSX = BRONZE / "DubaiPrivateSchoolsOpenData.xlsx"
OSM = BRONZE / "osm_schools_raw.json"
DB = ROOT / "data" / "silver.duckdb"
DUBAI = (24.60, 25.45, 54.80, 55.70)  # lat min, lat max, lon min, lon max (loose box)


def norm_name(s):
    s = re.sub(r"[^a-z0-9 ]", " ", str(s).lower())
    s = re.sub(r"\b(the|school|private|international|for|boys|girls|dubai|l l c|llc|est|establishment)\b", " ", s)
    return " ".join(s.split())


def fix_coords(lat, lon):
    """Some rows have latitude and longitude swapped. Returns (lat, lon, flag)."""
    if pd.isna(lat) or pd.isna(lon):
        return np.nan, np.nan, "missing"
    flag = "ok"
    if lat > 40 and lon < 40:  # swapped
        lat, lon, flag = lon, lat, "swapped"
    if not (DUBAI[0] <= lat <= DUBAI[1] and DUBAI[2] <= lon <= DUBAI[3]):
        return np.nan, np.nan, "outside_dubai"
    return float(lat), float(lon), flag


def year_from_label(label):
    """'2024/25 Enrollments' -> 2024; term-split years keep Autumn only (shortcut: first-term count)."""
    m = re.match(r"(\d{4})/\d{2}", str(label).strip())
    if not m:
        return None
    if re.search(r"Spring|Summer", str(label)):
        return None
    return int(m.group(1))


def haversine_m(lat1, lon1, lat2, lon2):
    p = math.pi / 180
    a = (math.sin((lat2 - lat1) * p / 2) ** 2
         + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lon2 - lon1) * p / 2) ** 2)
    return 12742000 * math.asin(math.sqrt(a))


def load_schools(xlsx=XLSX):
    m = pd.read_excel(xlsx, sheet_name="Main information 2024-2025", header=1).dropna(how="all")
    m = m.rename(columns={"Unnamed: 0": "school_id", "School Name": "school", "Location": "community",
                          "Curriculum": "curriculum", "Grades": "grades",
                          "Year Established in Dubai": "year_established",
                          "Latest DSIB Rating": "latest_rating"})
    co = [fix_coords(a, b) for a, b in zip(m["Latitude"], m["Longitude"])]
    m["lat"], m["lon"], m["coord_flag"] = zip(*co)
    m["community"] = m["community"].astype(str).str.strip().str.upper()
    schools = m[["school_id", "school", "community", "curriculum", "grades", "year_established",
                 "latest_rating", "lat", "lon", "coord_flag"]].copy()
    schools["school_id"] = schools["school_id"].astype(int)
    enrol_cols = [c for c in m.columns if re.search(r"Enrol", str(c))]
    rows = []
    for c in enrol_cols:
        y = year_from_label(c)
        if y is None:
            continue
        for sid, v in zip(m["school_id"].astype(int), m[c]):
            v = pd.to_numeric(v, errors="coerce")
            if pd.notna(v) and v > 0:
                rows.append((sid, y, int(v)))
    enrol = pd.DataFrame(rows, columns=["school_id", "year", "enrolment"])
    return schools, enrol, m


def load_fees(m, xlsx=XLSX):
    f = pd.read_excel(xlsx, sheet_name="Fees 2024-2025", header=1).dropna(how="all")
    grade_cols = [c for c in f.columns[3:] if pd.api.types.is_numeric_dtype(f[c])]
    f["avg_fee_2024"] = f[grade_cols].apply(pd.to_numeric, errors="coerce").replace(0, np.nan).mean(axis=1)
    f = f.rename(columns={"School Name": "school"})[["school", "avg_fee_2024"]].dropna()
    return f


def load_osm(path=OSM):
    els = json.load(open(path, encoding="utf-8"))["elements"]
    rows = []
    for e in els:
        t = e.get("tags", {})
        lat = e.get("lat", e.get("center", {}).get("lat"))
        lon = e.get("lon", e.get("center", {}).get("lon"))
        if t.get("name") and lat and lon:
            rows.append((t.get("name:en") or t["name"], lat, lon))
    return pd.DataFrame(rows, columns=["osm_name", "lat", "lon"])


def match_osm(schools, osm, max_m=500, min_ratio=0.6):
    """Match each regulator school to its best OSM school: near enough AND name similar enough."""
    on = [norm_name(n) for n in osm["osm_name"]]
    out = []
    for r in schools.itertuples():
        best = (None, 0.0, None)
        if pd.notna(r.lat):
            n = norm_name(r.school)
            for i, o in enumerate(osm.itertuples()):
                d = haversine_m(r.lat, r.lon, o.lat, o.lon)
                if d <= max_m:
                    ratio = difflib.SequenceMatcher(None, n, on[i]).ratio()
                    if ratio > best[1]:
                        best = (o.osm_name, ratio, d)
        ok = best[1] >= min_ratio
        out.append((r.school_id, best[0] if ok else None, round(best[1], 2) if ok else None,
                    round(best[2]) if ok else None))
    return pd.DataFrame(out, columns=["school_id", "osm_name", "name_ratio", "distance_m"])


def build(db=DB):
    schools, enrol, main = load_schools()
    fees = load_fees(main)
    schools = schools.merge(fees, on="school", how="left")
    osm = load_osm()
    match = match_osm(schools, osm)
    con = duckdb.connect(str(db))
    for name, df in [("schools", schools), ("enrolment", enrol), ("osm_schools", osm), ("school_osm_match", match)]:
        con.register("df_", df)
        con.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM df_")
        con.unregister("df_")
    con.close()
    dq = {
        "schools": len(schools),
        "coord_flags": schools["coord_flag"].value_counts().to_dict(),
        "enrolment_rows": len(enrol),
        "enrolment_years": [int(enrol["year"].min()), int(enrol["year"].max())],
        "fee_matched": int(schools["avg_fee_2024"].notna().sum()),
        "osm_records": len(osm),
        "osm_match_rate": round(float(match["osm_name"].notna().mean()), 3),
        "osm_unmatched": int(match["osm_name"].isna().sum()),  # counts only: no school names in any public file
    }
    (ROOT / "data" / "dq_report.json").write_text(json.dumps(dq, indent=2, ensure_ascii=False), encoding="utf-8")
    return dq


if __name__ == "__main__":
    print(json.dumps(build(), indent=2, ensure_ascii=False))
