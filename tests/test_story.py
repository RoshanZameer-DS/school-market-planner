import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from planner import build_story as B, score as S

pytestmark = pytest.mark.skipif(not (ROOT / "app_data" / "series.csv").exists(), reason="app_data not built")


def test_payload_matches_the_app_data():
    d = B.payload()
    assert d["city"]["series"][-1][1] == 387381 and d["city"]["series"][0][0] == 2010
    assert [r[0] for r in d["city"]["fc"]] == [2025, 2026, 2027] and all(r[2] < r[1] < r[3] for r in d["city"]["fc"])
    assert 0.5 < d["rep"]["coverage"] <= 1 and 0 < d["rep"]["skill3"] < 1
    assert len(d["comms"]) == 47 and len(d["schools"]) >= 200 and len(d["bt"]) == 12


def test_built_page_has_no_placeholder_and_no_external_requests():
    out, _ = B.build()
    html = out.read_text(encoding="utf-8")
    assert "__DATA__" not in html and "387381" in html
    assert not re.search(r'<script[^>]+src=|<link[^>]+href=|url\(\s*["\']?https?:|@import', html)   # nothing is loaded from outside at page load
    # the only outside addresses: the pinned map library and map style (loaded lazily) and the click-through to a full map
    allowed = ("https://unpkg.com/maplibre-gl@4.7.1/", "https://tiles.openfreemap.org/", "https://www.google.com/maps/")
    assert all(u.startswith(allowed) for u in re.findall(r"https?://[^\s\"'`)<]*", html))
    assert html.count("integrity = \"sha384-") == 2
    for sec in ("shortlist", "map", "communities", "method", "data"):
        assert f'id="{sec}"' in html and f'href="#{sec}"' in html


def test_page_has_anonymous_school_ids_only():
    d = B.payload()
    assert all(re.fullmatch(r"\d{3}", s["id"]) for s in d["schools"])


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
@pytest.mark.parametrize("w", [dict(demand=6, organic=4, price=4, gap=3, room=3), dict(demand=0, organic=10, price=0, gap=5, room=20), dict(demand=20, organic=0, price=0, gap=0, room=0)])
def test_slider_ranking_in_the_browser_matches_python(w, tmp_path):
    tpl = (ROOT / "story" / "template.html").read_text(encoding="utf-8")
    code = tpl.split("/*SCORE*/")[1].split("/*ENDSCORE*/")[0]
    d = B.payload()
    js = f"const D={json.dumps(d['comms'])};{code}\nconsole.log(JSON.stringify(scoreAll(D,{json.dumps(w)}).map(r=>[r.c.name,r.score])));"
    f = tmp_path / "run.js"
    f.write_text(js, encoding="utf-8")
    out = json.loads(subprocess.run(["node", str(f)], capture_output=True, text=True, check=True).stdout)
    cs = pd.read_csv(ROOT / "app_data" / "community_scores.csv")
    py = S.score(cs.drop(columns=["score", "rank", "top5_share"]), w).set_index("community")["score"]
    for name, sc in out:
        assert abs(sc - py[name.upper()]) <= 0.0011, (name, sc, py[name.upper()])


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_map_click_link_and_english_labels(tmp_path):
    tpl = (ROOT / "story" / "template.html").read_text(encoding="utf-8")
    code = tpl.split("/*VIEW*/")[1].split("/*ENDVIEW*/")[0]
    js = code + """
const layers=[{id:"road",type:"symbol",layout:{"text-field":["get","name"]}},{id:"shield",type:"symbol",layout:{"text-field":["to-string",["get","ref"]]}},
  {id:"place",type:"symbol",layout:{"text-field":"{name:latin}\\n{name:nonlatin}"}},{id:"water",type:"fill"}];
console.log(JSON.stringify([gmapsURL(25.2048,55.2708), englishLayers(layers), EN[1][1]]));"""
    f = tmp_path / "view.js"
    f.write_text(js, encoding="utf-8")
    url, ids, first = json.loads(subprocess.run(["node", str(f)], capture_output=True, text=True, check=True).stdout)
    assert url == "https://www.google.com/maps/search/?api=1&query=25.20480,55.27080&hl=en"
    assert ids == ["road", "place"] and first == "name_en"
