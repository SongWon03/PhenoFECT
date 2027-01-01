"""Offline regressions: preserve station/year row grouping in KMA exports."""
import csv
from collections import Counter
from datetime import date
from pathlib import Path
import sys

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))
# Import the actual package regardless of the clone's directory capitalization.
from importlib import import_module
pre = import_module(ROOT.name + ".Preprocessing")
STATIONS = pre.stn_dict
DATE_COLS = ["bud_burst_date", "flowering_date", "fullbloom_date"]
DAY_COLS = ["bud_burst_days", "flowering_days", "fullbloom_days"]


def expected_rows(path, plant, encoding):
    # Independent standard-library CSV/date oracle, not pandas parsing.
    with path.open(encoding=encoding, newline="") as f:
        reader = csv.reader(f)
        header = next(reader)
        indices = [i for i, x in enumerate(header) if x == plant][::2]
        result = Counter()
        for row in reader:
            if not row or row[0] not in STATIONS:
                continue
            values = []
            for i in indices:
                try:
                    d = date.fromisoformat(row[i].strip())
                    values += [d.isoformat(), (d-date(d.year,1,1)).days]
                except ValueError:
                    values += [None, None]
            if any(x is not None for x in values):
                result[(STATIONS[row[0]]["name_en"], *values)] += 1
        return result


def actual_rows(path):
    with path.open(encoding="utf-8", newline="") as f:
        return Counter(
            (r["location"], *[
                value for d, n in zip(DATE_COLS, DAY_COLS)
                for value in (r[d] or None, int(float(r[n])) if r[n] else None)
            ])
            for r in csv.DictReader(f)
        )


def run_fixture(tmp_path, monkeypatch, rows, new=False):
    monkeypatch.chdir(tmp_path)
    p = tmp_path / "input.csv"
    with p.open("w", encoding="cp949", newline="") as f:
        w = csv.writer(f)
        w.writerow(["지점","년도"]+["벚나무"]*6)
        for station, year, bud, flower, full in rows:
            w.writerow([station,year,bud,"",flower,"",full,""])
    pre.phenology_preprocessing.processing_phenology_data(p, {"벚나무":"cherry"},new=new)
    return expected_rows(p,"벚나무","cp949"), actual_rows(tmp_path/("new_cherry_phenology_data.csv" if new else "cherry_phenology_data.csv"))


def test_complete_years_and_leap_day(tmp_path, monkeypatch):
    expected, actual = run_fixture(tmp_path, monkeypatch, [
        ("안동",2020,"2020-02-29","2020-03-01","2020-03-05"),
        ("안동",2021,"2021-02-28","2021-03-01","2021-03-05"),
    ])
    assert actual == expected


def test_missing_middle_does_not_shift_later_year(tmp_path, monkeypatch):
    expected, actual = run_fixture(tmp_path, monkeypatch, [
        ("안동",2020,"2020-03-01","2020-03-05","2020-03-09"),
        ("안동",2021,"2021-03-02","","2021-03-10"),
        ("안동",2022,"2022-03-03","2022-03-07","2022-03-11"),
    ], new=True)
    assert actual == expected


def test_disjoint_missing_events_and_stations(tmp_path, monkeypatch):
    expected, actual = run_fixture(tmp_path, monkeypatch, [
        ("안동",2020,"","2020-03-05",""),
        ("안동",2021,"2021-03-02","",""),
        ("안동",2022,"","","2022-03-11"),
        ("서울",2020,"2020-03-01","2020-03-05","2020-03-09"),
        ("서울",2021," "," "," "),
    ])
    assert actual == expected


@pytest.mark.parametrize("plant,filename", [
    ("벚나무","cherry"), ("진달래","azalea"), ("개나리","forsythia")
])
def test_bundled_source_rows(tmp_path, monkeypatch, plant, filename):
    monkeypatch.chdir(tmp_path)
    source = ROOT / "Embedded_Dataset/Korea/OBS_phenology_data.csv"
    p = tmp_path / "original_cp949.csv"
    p.write_text(source.read_text(encoding="utf-8-sig"), encoding="cp949")
    expected = expected_rows(p,plant,"cp949")
    pre.phenology_preprocessing.processing_phenology_data(p,{plant:filename})
    actual = actual_rows(tmp_path / f"{filename}_phenology_data.csv")
    assert actual == expected, (
        f"expected={sum(expected.values())} actual={sum(actual.values())}; "
        f"missing={sum((expected-actual).values())} extra={sum((actual-expected).values())}"
    )
