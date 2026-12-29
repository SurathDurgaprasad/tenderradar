from datetime import date

from tenderradar.state import SeenStore

D1, D2 = date(2026, 12, 26), date(2026, 12, 27)


def test_unseen_tender_is_new(tmp_path):
    with SeenStore(tmp_path / "s.db") as s:
        assert s.is_new("T1", D1)
        assert s.first_seen("T1") is None


def test_tender_seen_on_earlier_day_is_not_new(tmp_path):
    with SeenStore(tmp_path / "s.db") as s:
        s.mark_seen(["T1"], D1)
        assert not s.is_new("T1", D2)


def test_rerunning_same_day_is_idempotent(tmp_path):
    with SeenStore(tmp_path / "s.db") as s:
        s.mark_seen(["T1"], D2)
        assert s.is_new("T1", D2)


def test_mark_seen_keeps_earliest_date(tmp_path):
    with SeenStore(tmp_path / "s.db") as s:
        s.mark_seen(["T1"], D1)
        s.mark_seen(["T1"], D2)
        assert s.first_seen("T1") == D1


def test_state_persists_across_instances(tmp_path):
    with SeenStore(tmp_path / "s.db") as s:
        s.mark_seen(["T1"], D1)
    with SeenStore(tmp_path / "s.db") as s:
        assert s.first_seen("T1") == D1


def test_backfilled_earlier_run_moves_first_seen_back(tmp_path):
    with SeenStore(tmp_path / "s.db") as s:
        s.mark_seen(["T1"], D2)
        s.mark_seen(["T1"], D1)
        assert s.first_seen("T1") == D1
