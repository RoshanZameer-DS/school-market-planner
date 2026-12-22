"""Publication hygiene: no company or brand names, no school names, no contacts in anything that ships."""
import re
import sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
SHIPPED = [ROOT / "streamlit_app.py", ROOT / "README.md", ROOT / "requirements.txt", *ROOT.glob("planner/*.py"),
           *ROOT.glob("app_data/*"), *ROOT.glob(".streamlit/*"), *ROOT.glob("story/*.html")]
BANNED = ["nord anglia", "nordanglia", "emirates airline", "fly emirates", "etihad", "majid al futtaim", "saudia", "boeing", "airbus",
          "gems education", "taaleem", "aldar", "co-authored-by", "generated with", "chatgpt", "claude", "anthropic", "openai"]


def _text(p):
    return p.read_text(encoding="utf-8", errors="ignore").lower()


def test_shipped_files_exist():
    assert (ROOT / "streamlit_app.py").exists() and (ROOT / "README.md").exists() and list(ROOT.glob("app_data/*.csv"))


@pytest.mark.parametrize("word", BANNED)
def test_no_banned_names(word):
    hits = [p.name for p in SHIPPED if p.is_file() and word in _text(p)]
    assert not hits, f"{word!r} found in {hits}"


def test_credits_line_present_in_app_and_readme():
    for p in (ROOT / "streamlit_app.py", ROOT / "README.md"):
        t = _text(p)
        assert "knowledge and human development authority" in t and "openstreetmap contributors" in t, p.name


def test_no_emails_phones_or_school_names_in_public_data():
    duckdb = pytest.importorskip("duckdb")
    db = ROOT / "data" / "silver.duckdb"
    if not db.exists():
        pytest.skip("silver database not built")
    names = [r[0].lower() for r in duckdb.connect(str(db), read_only=True).execute("select school from schools").fetchall()]
    for p in [*ROOT.glob("app_data/*.csv"), *ROOT.glob("app_data/*.json"), *ROOT.glob("story/*.html")]:
        t = _text(p)
        assert not re.search(r"[\w.]+@[\w.]+\.[A-Za-z]{2,}", t), p.name  # letters-only ending, so "lib@4.7.1" is not an email
        assert not re.search(r"(?<![\d.])\+?971[\d\s-]{7,}", t), p.name
        found = [n for n in names if len(n) > 8 and n in t]
        assert not found, f"school name in {p.name}"
