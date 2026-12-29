"""`tenderradar export` writes the digest as JSON for the static web demo."""
from __future__ import annotations

import json

from tenderradar.cli import main
from test_cli import args


def test_export_writes_json_without_touching_state(root, tmp_path, capsys):
    out = tmp_path / "web" / "digest.json"
    rc = main(["export", "--date", "2026-12-27", "--out", str(out), *args(root, tmp_path)])
    assert rc == 0
    assert not (tmp_path / "seen.sqlite3").exists(), "export must never create or record state"
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["date"] == "2026-12-27" and data["sample_data"] is True
    assert data["counts"]["matches"] == len(data["matches"]) >= 3
    assert data["counts"]["near_misses"] == len(data["near_misses"]) >= 3
    assert "authoritative" in data["authoritative"]
    first = data["matches"][0]
    assert [c["name"] for c in first["components"]] == ["relevance", "location", "value", "eligibility", "deadline", "emd"]
    assert abs(sum(c["points"] for c in first["components"]) - first["score"]) <= 1
    assert data["matches"] == sorted(data["matches"], key=lambda m: -m["score"])
    assert all(m["near_miss_reason"] for m in data["near_misses"])
    assert "written to" in capsys.readouterr().out


def test_export_leaves_out_contact_details(root, tmp_path):
    out = tmp_path / "d.json"
    main(["export", "--date", "2026-12-27", "--out", str(out), *args(root, tmp_path)])
    text = out.read_text(encoding="utf-8")
    assert "@" not in text and "+91" not in text and "contact" not in text


def test_export_is_the_same_after_a_recorded_digest(root, tmp_path):
    """The web demo shows the whole day even when the dedup store already saw it."""
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    main(["export", "--date", "2026-12-27", "--out", str(a), *args(root, tmp_path)])
    main(["digest", "--date", "2026-12-27", "--out", str(tmp_path / "out"), *args(root, tmp_path)])
    main(["export", "--date", "2026-12-27", "--out", str(b), *args(root, tmp_path)])
    assert a.read_text(encoding="utf-8") == b.read_text(encoding="utf-8")


def test_committed_web_sample_matches_the_cli(root, tmp_path, monkeypatch):
    monkeypatch.chdir(root)
    for name in ("PROFILE", "SCORING", "DATA", "STATE", "OUT"):
        monkeypatch.delenv(f"TENDERRADAR_{name}", raising=False)
    out = tmp_path / "fresh.json"
    main(["export", "--date", "2026-12-27", "--out", str(out), "--state", str(tmp_path / "s.db")])
    committed = (root / "site" / "data" / "sample-digest.json").read_text(encoding="utf-8")
    assert out.read_text(encoding="utf-8") == committed, "run: tenderradar export --date 2026-12-27"
