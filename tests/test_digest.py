import re
from datetime import date, timedelta

import pytest

from tenderradar.digest import build_digest, render_html, render_markdown, render_text, write_digest
from tenderradar.models import Eligibility
from tenderradar.state import SeenStore

D1, D2 = date(2026, 12, 26), date(2026, 12, 27)


@pytest.fixture
def tenders(make_tender):
    return [
        make_tender(id="GOOD-1", published=D1, deadline=D2 + timedelta(days=30)),
        make_tender(id="URGENT-1", published=D1, deadline=D2 + timedelta(days=2)),
        make_tender(id="INELIG-1", published=D1,
                    eligibility=Eligibility(min_turnover=10**10, min_years=0, certifications=[])),
        make_tender(id="EXPIRED-1", published=D1 - timedelta(days=20), deadline=D1 - timedelta(days=1)),
        make_tender(id="EXCL-1", published=D1, description="Catering for staff canteen with CCTV"),
        make_tender(id="DAY2-1", published=D2, title="Electrical wiring and UPS for depot"),
        make_tender(id="FUTURE-1", published=D2 + timedelta(days=1)),
    ]


def test_digest_lists_matches_sorted_and_skips_expired_excluded_future(tenders, profile, config, tmp_path):
    with SeenStore(tmp_path / "s.db") as s:
        d = build_digest(tenders, profile, config, D2, s)
    ids = [r.tender.id for r in d.matches]
    assert "GOOD-1" in ids and "DAY2-1" in ids
    assert not {"EXPIRED-1", "EXCL-1", "FUTURE-1"} & set(ids)
    assert [r.score for r in d.matches] == sorted((r.score for r in d.matches), reverse=True)
    assert d.expired_count == 1 and d.excluded_count == 1


def test_digest_near_misses_carry_failure_reason(tenders, profile, config, tmp_path):
    with SeenStore(tmp_path / "s.db") as s:
        d = build_digest(tenders, profile, config, D2, s)
    [nm] = [r for r in d.near_misses if r.tender.id == "INELIG-1"]
    assert "turnover" in nm.headline_reason.lower()


def test_dedup_across_days(tenders, profile, config, tmp_path):
    with SeenStore(tmp_path / "s.db") as s:
        day1 = build_digest(tenders, profile, config, D1, s)
        day2 = build_digest(tenders, profile, config, D2, s)
    day1_ids = {r.tender.id for r in day1.matches + day1.near_misses}
    day2_ids = {r.tender.id for r in day2.matches + day2.near_misses}
    assert "GOOD-1" in day1_ids
    assert "DAY2-1" not in day1_ids          # not yet published on day 1
    assert day2_ids == {"DAY2-1"}            # everything else already seen
    assert day2.already_seen_count == len(day1_ids)


def test_rerun_same_day_gives_same_digest(tenders, profile, config, tmp_path):
    with SeenStore(tmp_path / "s.db") as s:
        a = build_digest(tenders, profile, config, D2, s)
        b = build_digest(tenders, profile, config, D2, s)
    assert [r.tender.id for r in a.matches] == [r.tender.id for r in b.matches]


def test_no_record_mode_does_not_touch_state(tenders, profile, config, tmp_path):
    with SeenStore(tmp_path / "s.db") as s:
        build_digest(tenders, profile, config, D1, s, record=False)
        assert s.first_seen("GOOD-1") is None


def test_renderers_highlight_deadlines_and_include_reasons(tenders, profile, config, tmp_path):
    with SeenStore(tmp_path / "s.db") as s:
        d = build_digest(tenders, profile, config, D2, s)
    html, md, txt = render_html(d), render_markdown(d), render_text(d)
    assert re.search(r'class="[^"]*\burgent\b[^"]*" id="URGENT-1"', html)
    assert not re.search(r'class="[^"]*\burgent\b[^"]*" id="GOOD-1"', html)
    assert "2026-12-27" in html and "2026-12-27" in md and "2026-12-27" in txt
    assert "Near misses" in md and "turnover" in md.lower()
    assert "URGENT" in md and "URGENT" in txt


def test_html_escapes_tender_text(make_tender, profile, config, tmp_path):
    t = make_tender(id="XSS-1", title="CCTV <script>alert(1)</script> cabling", published=D1)
    with SeenStore(tmp_path / "s.db") as s:
        html = render_html(build_digest([t], profile, config, D2, s))
    assert "<script>alert" not in html
    assert "&lt;script&gt;" in html


def test_empty_digest_renders(profile, config, tmp_path):
    with SeenStore(tmp_path / "s.db") as s:
        d = build_digest([], profile, config, D2, s)
    assert "No new matches" in render_markdown(d)
    assert "No new matches" in render_html(d)


def test_write_digest_creates_files_including_unsent_email(tenders, profile, config, tmp_path):
    with SeenStore(tmp_path / "s.db") as s:
        d = build_digest(tenders, profile, config, D2, s)
    paths = write_digest(d, tmp_path / "out", email_to="bids@example.com", email_from="radar@example.com")
    assert set(paths) == {"html", "markdown", "text", "email"}
    for p in paths.values():
        assert p.exists() and p.stat().st_size > 0
    eml = paths["email"].read_text(encoding="utf-8")
    assert "Subject: tenderradar digest 2026-12-27" in eml
    assert "To: bids@example.com" in eml
    assert "X-Tenderradar-Not-Sent: true" in eml


def test_every_format_says_the_official_document_is_authoritative(tenders, profile, config, tmp_path):
    with SeenStore(tmp_path / "s.db") as s:
        d = build_digest(tenders, profile, config, D2, s)
    for out in (render_html(d), render_markdown(d), render_text(d)):
        assert "official tender document" in out and "authoritative" in out


def test_html_deadline_strip_links_each_match_in_the_window(tenders, profile, config, tmp_path):
    with SeenStore(tmp_path / "s.db") as s:
        d = build_digest(tenders, profile, config, D2, s)
    html = render_html(d)
    strip = html[html.index('class="marks"'):html.index('class="axis"')]
    for r in d.matches:
        if r.days_left <= 30:
            assert f'href="#{r.tender.id}"' in strip
    assert re.search(r'class="mk soon" href="#URGENT-1"', strip)
    assert not re.search(r'class="mk soon" href="#GOOD-1"', strip)
