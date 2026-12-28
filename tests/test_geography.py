"""Check geographic coverage on the same rows that the parser writes."""

import gzip
import json
import sys

import pandas as pd
import pytest

import list_locations
import parse_ror


@pytest.mark.parametrize("second", [("1", "2", "1"), ("2", "1", "1"), ("1", "1", "2")])
def test_village_count(tmp_path, monkeypatch, capsys, second):
    for district, tahsil, village in [("1", "1", "1"), second]:
        folder = tmp_path / f"district_{district}" / f"tahsil_{tahsil}"
        folder.mkdir(parents=True, exist_ok=True)
        row = {
            "district_code": district,
            "district_name": "D",
            "tahsil_code": tahsil,
            "tahsil_name": tahsil,
            "village_code": village,
            "village_name": village,
            "ri_code": "1",
            "ri_name": "R",
            "ok": True,
            "khatiyan": "1",
            "khatiyan_value": "1",
            "fetched_at": "2026-01-01",
            "cells": ["X ପି: Y ଜା: Z ବା: W", "A ପି: B ଜା: C ବା: D"],
        }
        with gzip.open(folder / f"village_{village}.jsonl.gz", "wt") as stream:
            stream.write(json.dumps(row) + "\n")

    with gzip.open(folder / "village_9.jsonl.gz", "wt") as stream:
        stream.write(json.dumps({"ok": True, "cells": []}) + "\n")
        stream.write(json.dumps({"ok": True, "cells": [""]}) + "\n")
        stream.write("broken\n")

    out = tmp_path / "tenants.parquet"
    monkeypatch.setattr(sys, "argv", ["parse", "--ror", str(tmp_path), "--out", str(out)])
    parse_ror.main()
    frame = pd.read_parquet(out)
    assert len(frame) == 4
    keys = ["district_code", "tahsil_code", "village_code"]
    assert set(frame[keys].itertuples(index=False, name=None)) == {("1", "1", "1"), second}
    summary = capsys.readouterr().out
    assert f"districts {len({'1', second[0]})}, villages 2\n" in summary
    assert "4 successful, 2 with no tenant rows" in summary
    assert "1 invalid JSON lines" in summary


@pytest.mark.parametrize(
    "tahsils, villages, expected",
    [(2, 201, "partial"), (1, 202, "-0.50%"), (1, 201, "counts within tolerance")],
)
def test_frame_summary(tmp_path, monkeypatch, capsys, tahsils, villages, expected):
    monkeypatch.setattr(list_locations, "RAW", tmp_path)
    monkeypatch.setattr(list_locations, "FRAME", tmp_path / "villages.parquet")
    monkeypatch.setattr(
        list_locations,
        "EXPECTED",
        dict(districts=1, tahsils=tahsils, ri_circles=1, villages=villages),
    )
    folder = tmp_path / "district_1"
    folder.mkdir()
    row = {
        f"{unit}_{field}": "1"
        for unit in ("district", "tahsil", "ri", "village")
        for field in ("code", "name")
    }
    rows = [dict(row, village_code=str(i)) for i in range(201)]
    checkpoint = folder / "tahsil_1.json"
    checkpoint.write_text(json.dumps(rows))
    list_locations.assemble()
    assert expected in capsys.readouterr().out
    checkpoint.write_text(json.dumps(rows + [rows[0]]))
    with pytest.raises(AssertionError, match="duplicate villages"):
        list_locations.assemble()
    assert len(pd.read_parquet(list_locations.FRAME)) == len(rows)
