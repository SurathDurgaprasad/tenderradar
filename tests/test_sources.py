import json
import re
from datetime import date

import pytest

from tenderradar.sources import LocalFileSource, SourceError, TenderSource


def test_source_interface_is_abstract():
    with pytest.raises(TypeError):
        TenderSource()  # type: ignore[abstract]


def test_local_file_source_is_a_tender_source(root):
    assert isinstance(LocalFileSource(root / "data" / "tenders.json"), TenderSource)


def test_json_and_csv_samples_load_identically(root):
    j = LocalFileSource(root / "data" / "tenders.json").fetch()
    c = LocalFileSource(root / "data" / "tenders.csv").fetch()
    strip = lambda ts: [t.__class__(**{**t.__dict__, "source": ""}) for t in ts]
    assert strip(j) == strip(c)


def test_sample_data_has_at_least_25_unique_tenders(root):
    tenders = LocalFileSource(root / "data" / "tenders.json").fetch()
    assert len(tenders) >= 25
    assert len({t.id for t in tenders}) == len(tenders)


def test_sample_contacts_are_obviously_fake(root):
    for t in LocalFileSource(root / "data" / "tenders.json").fetch():
        assert t.contact_email.endswith("@example.com"), t.id
        assert re.fullmatch(r"\+91 90000 000\d\d", t.contact_phone), t.id
        assert "fictional" in t.issuing_body.lower(), t.id


def test_json_parses_dates_and_eligibility(tmp_path):
    p = tmp_path / "t.json"
    p.write_text(json.dumps([{
        "id": "X1", "title": "CCTV", "issuing_body": "B (fictional)", "category": "IT",
        "location": "Telangana", "estimated_value": 1000000, "emd": None,
        "published": "2026-12-20", "deadline": "2027-01-05",
        "eligibility": {"min_turnover": 5, "min_years": 1, "certifications": ["ISO 9001"]},
        "description": "d",
    }]), encoding="utf-8")
    [t] = LocalFileSource(p).fetch()
    assert t.deadline == date(2027, 1, 5)
    assert t.emd is None
    assert t.eligibility.certifications == ["ISO 9001"]
    assert t.source == "local:t.json"


def test_missing_required_field_raises_source_error(tmp_path):
    p = tmp_path / "t.json"
    p.write_text(json.dumps([{"id": "X1", "title": "no dates"}]), encoding="utf-8")
    with pytest.raises(SourceError, match="X1"):
        LocalFileSource(p).fetch()


def test_unsupported_extension_raises(tmp_path):
    p = tmp_path / "t.xml"
    p.write_text("<x/>", encoding="utf-8")
    with pytest.raises(SourceError, match="Unsupported"):
        LocalFileSource(p).fetch()


def test_missing_file_raises(tmp_path):
    with pytest.raises(SourceError, match="not found"):
        LocalFileSource(tmp_path / "nope.json").fetch()
