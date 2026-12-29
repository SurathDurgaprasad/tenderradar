from tenderradar.cli import main


def args(root, tmp_path, *extra):
    return [
        *extra,
        "--profile", str(root / "config" / "profile.yaml"),
        "--config", str(root / "config" / "scoring.yaml"),
        "--data", str(root / "data" / "tenders.json"),
        "--state", str(tmp_path / "seen.sqlite3"),
    ]


def test_cli_digest_writes_files(root, tmp_path, capsys):
    rc = main(["digest", "--date", "2026-12-27", "--out", str(tmp_path / "out"), *args(root, tmp_path)])
    assert rc == 0
    out = tmp_path / "out"
    for name in ("digest-2026-12-27.html", "digest-2026-12-27.md", "digest-2026-12-27.txt", "email-2026-12-27.eml"):
        assert (out / name).exists(), name
    assert "matches" in capsys.readouterr().out.lower()


def test_cli_digest_on_sample_data_has_matches_and_near_misses(root, tmp_path):
    from tenderradar.config import load_scoring_config
    from tenderradar.digest import build_digest
    from tenderradar.profile import load_profile
    from tenderradar.sources import LocalFileSource
    from tenderradar.state import SeenStore
    from datetime import date

    with SeenStore(tmp_path / "s.db") as s:
        d = build_digest(
            LocalFileSource(root / "data" / "tenders.json").fetch(),
            load_profile(root / "config" / "profile.yaml"),
            load_scoring_config(root / "config" / "scoring.yaml"),
            date(2026, 12, 27), s,
        )
    assert len(d.matches) >= 3
    assert len(d.near_misses) >= 3
    assert d.expired_count >= 1 and d.excluded_count >= 1
    assert any(r.urgent for r in d.matches + d.near_misses)


def test_cli_rejects_bad_date(root, tmp_path, capsys):
    rc = main(["digest", "--date", "27-12-2026", "--out", str(tmp_path), *args(root, tmp_path)])
    assert rc == 2
    assert "date" in capsys.readouterr().err.lower()


def test_cli_score_explains_one_tender(root, tmp_path, capsys):
    from tenderradar.sources import LocalFileSource
    tid = LocalFileSource(root / "data" / "tenders.json").fetch()[0].id
    rc = main(["score", "--date", "2026-12-27", "--id", tid, *args(root, tmp_path)])
    out = capsys.readouterr().out
    assert rc == 0
    assert tid in out and "relevance" in out and "deadline" in out


def test_cli_score_unknown_id_fails(root, tmp_path, capsys):
    rc = main(["score", "--date", "2026-12-27", "--id", "NOPE", *args(root, tmp_path)])
    assert rc == 1


def test_cli_list_shows_all_tenders(root, tmp_path, capsys):
    rc = main(["list", "--date", "2026-12-27", *args(root, tmp_path)])
    assert rc == 0
    assert capsys.readouterr().out.count("\n") >= 25


def test_cli_digest_dry_run_leaves_state_untouched(root, tmp_path):
    main(["digest", "--date", "2026-12-27", "--out", str(tmp_path / "o"), "--no-record", *args(root, tmp_path)])
    from tenderradar.state import SeenStore
    with SeenStore(tmp_path / "seen.sqlite3") as s:
        assert s.count() == 0
