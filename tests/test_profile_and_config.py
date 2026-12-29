from datetime import date

import pytest

from tenderradar.config import ScoringConfig, load_scoring_config
from tenderradar.profile import ProfileError, load_profile

PROFILE_YAML = """
name: Demo Co (fictional)
capabilities: [cctv, networking]
excluded_keywords: [catering]
states_served: [Telangana]
nearby_states: []
min_contract_value: 100000
max_contract_value: 5000000
turnover: 9000000
years_in_business: 4
certifications: [ISO 9001]
emd_budget: 100000
"""


def test_load_profile_from_yaml(tmp_path):
    p = tmp_path / "profile.yaml"
    p.write_text(PROFILE_YAML, encoding="utf-8")
    prof = load_profile(p)
    assert prof.name == "Demo Co (fictional)"
    assert prof.capabilities == ["cctv", "networking"]
    assert prof.emd_budget == 100000


def test_load_profile_missing_field_raises_clear_error(tmp_path):
    p = tmp_path / "profile.yaml"
    p.write_text(PROFILE_YAML.replace("turnover: 9000000\n", ""), encoding="utf-8")
    with pytest.raises(ProfileError, match="turnover"):
        load_profile(p)


def test_load_profile_rejects_min_above_max(tmp_path):
    p = tmp_path / "profile.yaml"
    p.write_text(PROFILE_YAML.replace("min_contract_value: 100000", "min_contract_value: 9000000"), encoding="utf-8")
    with pytest.raises(ProfileError, match="min_contract_value"):
        load_profile(p)


def test_shipped_profile_and_scoring_config_load(root):
    prof = load_profile(root / "config" / "profile.yaml")
    cfg = load_scoring_config(root / "config" / "scoring.yaml")
    assert prof.capabilities
    assert sum(cfg.weights.values()) > 0


def test_scoring_config_rejects_unknown_weight():
    with pytest.raises(ValueError, match="Unknown weight"):
        ScoringConfig(weights={"relevance": 1, "location": 1, "value": 1, "eligibility": 1, "deadline": 1, "emd": 1, "vibes": 1})


def test_scoring_config_rejects_unknown_key(tmp_path):
    p = tmp_path / "s.yaml"
    p.write_text("match_threshold: 50\nbogus: 1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="bogus"):
        load_scoring_config(p)


def test_scoring_config_loads_overrides(tmp_path):
    p = tmp_path / "s.yaml"
    p.write_text("match_threshold: 70\nnear_miss_floor: 45\n", encoding="utf-8")
    cfg = load_scoring_config(p)
    assert (cfg.match_threshold, cfg.near_miss_floor) == (70, 45)
