import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from planner import silver


def test_swapped_coords_are_fixed():
    lat, lon, flag = silver.fix_coords(55.3, 25.2)
    assert (lat, lon, flag) == (25.2, 55.3, "swapped")


def test_good_and_bad_coords():
    assert silver.fix_coords(25.2, 55.3)[2] == "ok"
    assert silver.fix_coords(10.0, 10.0)[2] == "outside_dubai"
    assert silver.fix_coords(float("nan"), 55.3)[2] == "missing"


def test_year_labels_keep_first_term_only():
    assert silver.year_from_label("2024/25 Enrollments") == 2024
    assert silver.year_from_label("2020/21 Autumn Enrollments") == 2020
    assert silver.year_from_label("2020/21 Spring Enrollments") is None


def test_name_normalisation_matches_variants():
    a = silver.norm_name("Al Adab Iranian Private School for Boys")
    b = silver.norm_name("Al Adab Iranian School Boys")
    assert a == b


@pytest.mark.skipif(not silver.XLSX.exists(), reason="raw workbook not downloaded")
def test_real_file_loads_clean():
    schools, enrol, _ = silver.load_schools()
    assert len(schools) >= 200 and schools["school_id"].is_unique
    ok = schools.dropna(subset=["lat"])
    assert ok["lat"].between(24.6, 25.45).all() and ok["lon"].between(54.8, 55.7).all()
    assert enrol["year"].min() == 2010 and enrol["year"].max() == 2024
    assert (enrol["enrolment"] > 0).all()
