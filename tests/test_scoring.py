"""Scoring edge cases. Every test fixes 'today' so results are deterministic."""
from datetime import date, timedelta

import pytest

from tenderradar.config import ScoringConfig
from tenderradar.models import Eligibility
from tenderradar.scoring import Status, score_all, score_tender


def comp(result, name):
    return result.components[name]


# --- baseline ---------------------------------------------------------------

def test_strong_tender_is_a_match_with_reasons_for_every_component(make_tender, profile, config, today):
    r = score_tender(make_tender(), profile, config, today)
    assert r.status is Status.MATCH
    assert config.match_threshold <= r.score <= 100
    assert set(r.components) == {"relevance", "location", "value", "eligibility", "deadline", "emd"}
    for c in r.components.values():
        assert c.reason, f"component {c.name} has no reason"
        assert 0.0 <= c.fraction <= 1.0
    assert r.reasons and all(isinstance(x, str) and x for x in r.reasons)


def test_score_is_integer_between_0_and_100(make_tender, profile, config, today):
    r = score_tender(make_tender(), profile, config, today)
    assert isinstance(r.score, int)
    assert 0 <= r.score <= 100


def test_irrelevant_tender_scores_low(make_tender, profile, config, today):
    t = make_tender(title="Supply of school uniforms", category="Textiles", description="Cotton uniforms and shoes for students.")
    r = score_tender(t, profile, config, today)
    assert comp(r, "relevance").fraction == 0.0
    assert r.status in (Status.LOW, Status.NEAR_MISS)
    assert r.score < config.match_threshold


# --- deadline ---------------------------------------------------------------

def test_expired_tender_is_excluded_with_zero_score(make_tender, profile, config, today):
    r = score_tender(make_tender(deadline=today - timedelta(days=1)), profile, config, today)
    assert r.status is Status.EXPIRED
    assert r.score == 0
    assert any("expired" in x.lower() for x in r.reasons)


def test_deadline_today_is_not_expired_but_gets_zero_deadline_points(make_tender, profile, config, today):
    r = score_tender(make_tender(deadline=today), profile, config, today)
    assert r.status is not Status.EXPIRED
    assert r.days_left == 0
    assert comp(r, "deadline").fraction == 0.0
    assert "today" in comp(r, "deadline").reason.lower()


def test_deadline_exactly_n_days_gets_full_points(make_tender, profile, config, today):
    n = config.min_days_to_prepare
    r = score_tender(make_tender(deadline=today + timedelta(days=n)), profile, config, today)
    assert comp(r, "deadline").fraction == 1.0


def test_deadline_under_n_days_is_penalised_proportionally(make_tender, profile, config, today):
    n = config.min_days_to_prepare
    full = score_tender(make_tender(deadline=today + timedelta(days=n)), profile, config, today)
    short = score_tender(make_tender(deadline=today + timedelta(days=n - 1)), profile, config, today)
    assert comp(short, "deadline").fraction == pytest.approx((n - 1) / n)
    assert short.score < full.score
    assert "penal" in comp(short, "deadline").reason.lower()


def test_urgent_flag_set_within_urgent_days(make_tender, profile, config, today):
    assert score_tender(make_tender(deadline=today + timedelta(days=3)), profile, config, today).urgent
    assert not score_tender(make_tender(deadline=today + timedelta(days=30)), profile, config, today).urgent


# --- eligibility (hard fails) ---------------------------------------------

def test_turnover_below_minimum_is_hard_fail_score_zero(make_tender, profile, config, today):
    t = make_tender(eligibility=Eligibility(min_turnover=profile.turnover + 1, min_years=0, certifications=[]))
    r = score_tender(t, profile, config, today)
    assert r.status in (Status.INELIGIBLE, Status.NEAR_MISS)
    assert r.score == 0
    assert r.hard_fails and "turnover" in r.hard_fails[0].lower()
    assert r.potential_score > 0


def test_turnover_equal_to_minimum_passes(make_tender, profile, config, today):
    t = make_tender(eligibility=Eligibility(min_turnover=profile.turnover, min_years=0, certifications=[]))
    r = score_tender(t, profile, config, today)
    assert not r.hard_fails
    assert comp(r, "eligibility").fraction == 1.0


def test_years_below_minimum_is_hard_fail(make_tender, profile, config, today):
    t = make_tender(eligibility=Eligibility(min_turnover=0, min_years=profile.years_in_business + 1, certifications=[]))
    r = score_tender(t, profile, config, today)
    assert r.score == 0
    assert any("years" in h.lower() for h in r.hard_fails)


def test_years_equal_to_minimum_passes(make_tender, profile, config, today):
    t = make_tender(eligibility=Eligibility(min_turnover=0, min_years=profile.years_in_business, certifications=[]))
    assert not score_tender(t, profile, config, today).hard_fails


def test_missing_certification_is_hard_fail_naming_the_cert(make_tender, profile, config, today):
    t = make_tender(eligibility=Eligibility(min_turnover=0, min_years=0, certifications=["ISO 27001"]))
    r = score_tender(t, profile, config, today)
    assert r.score == 0
    assert any("ISO 27001" in h for h in r.hard_fails)


def test_certification_match_is_case_insensitive(make_tender, profile, config, today):
    t = make_tender(eligibility=Eligibility(min_turnover=0, min_years=0, certifications=["iso 9001"]))
    assert not score_tender(t, profile, config, today).hard_fails


def test_multiple_hard_fails_are_all_reported(make_tender, profile, config, today):
    t = make_tender(eligibility=Eligibility(min_turnover=10**10, min_years=99, certifications=["CMMI Level 5"]))
    assert len(score_tender(t, profile, config, today).hard_fails) == 3


# --- EMD --------------------------------------------------------------------

def test_emd_over_budget_is_hard_fail(make_tender, profile, config, today):
    r = score_tender(make_tender(emd=profile.emd_budget + 1), profile, config, today)
    assert r.score == 0
    assert any("emd" in h.lower() for h in r.hard_fails)


def test_emd_equal_to_budget_is_affordable(make_tender, profile, config, today):
    r = score_tender(make_tender(emd=profile.emd_budget), profile, config, today)
    assert not r.hard_fails
    assert comp(r, "emd").fraction == 1.0


def test_emd_over_budget_can_be_soft_via_config(make_tender, profile, today):
    cfg = ScoringConfig(emd_over_budget_hard_fail=False)
    r = score_tender(make_tender(emd=profile.emd_budget * 2), profile, cfg, today)
    assert not r.hard_fails
    assert comp(r, "emd").fraction == 0.0
    assert r.score > 0


def test_emd_missing_or_exempt_is_full_points(make_tender, profile, config, today):
    for emd in (None, 0):
        r = score_tender(make_tender(emd=emd), profile, config, today)
        assert comp(r, "emd").fraction == 1.0


# --- value ------------------------------------------------------------------

@pytest.mark.parametrize("attr", ["min_contract_value", "max_contract_value"])
def test_value_on_boundary_gets_full_points(make_tender, profile, config, today, attr):
    r = score_tender(make_tender(estimated_value=getattr(profile, attr)), profile, config, today)
    assert comp(r, "value").fraction == 1.0


def test_value_below_minimum_decays_linearly(make_tender, profile, config, today):
    r = score_tender(make_tender(estimated_value=profile.min_contract_value / 2), profile, config, today)
    assert comp(r, "value").fraction == pytest.approx(0.5)


def test_value_above_maximum_is_soft_penalty_by_default(make_tender, profile, config, today):
    r = score_tender(make_tender(estimated_value=profile.max_contract_value * 4), profile, config, today)
    assert comp(r, "value").fraction == pytest.approx(0.25)
    assert not r.hard_fails


def test_value_above_maximum_hard_fail_when_configured(make_tender, profile, today):
    cfg = ScoringConfig(value_above_max_hard_fail=True)
    r = score_tender(make_tender(estimated_value=profile.max_contract_value + 1), profile, cfg, today)
    assert r.score == 0 and r.hard_fails


def test_value_not_disclosed_is_neutral(make_tender, profile, config, today):
    r = score_tender(make_tender(estimated_value=None), profile, config, today)
    assert comp(r, "value").fraction == 0.5
    assert "not disclosed" in comp(r, "value").reason.lower()


# --- location ---------------------------------------------------------------

def test_location_served_state_full(make_tender, profile, config, today):
    assert comp(score_tender(make_tender(location="andhra pradesh"), profile, config, today), "location").fraction == 1.0


def test_location_nearby_state_half(make_tender, profile, config, today):
    assert comp(score_tender(make_tender(location="Karnataka"), profile, config, today), "location").fraction == 0.5


def test_location_pan_india_partial(make_tender, profile, config, today):
    assert comp(score_tender(make_tender(location="Pan-India"), profile, config, today), "location").fraction == 0.75


def test_location_unserved_state_zero(make_tender, profile, config, today):
    r = score_tender(make_tender(location="Punjab"), profile, config, today)
    assert comp(r, "location").fraction == 0.0
    assert "punjab" in comp(r, "location").reason.lower()


# --- exclusions & weights --------------------------------------------------

def test_excluded_keyword_excludes_tender(make_tender, profile, config, today):
    t = make_tender(description="CCTV plus civil construction of a boundary wall.")
    r = score_tender(t, profile, config, today)
    assert r.status is Status.EXCLUDED
    assert r.score == 0
    assert any("civil construction" in x for x in r.reasons)


def test_weights_come_from_config(make_tender, profile, today):
    t = make_tender(location="Punjab")  # location fraction 0
    only_loc = ScoringConfig(weights={"relevance": 0, "location": 1, "value": 0, "eligibility": 0, "deadline": 0, "emd": 0})
    no_loc = ScoringConfig(weights={"relevance": 0, "location": 0, "value": 1, "eligibility": 0, "deadline": 0, "emd": 0})
    assert score_tender(t, profile, only_loc, today).score == 0
    assert score_tender(t, profile, no_loc, today).score == 100


def test_points_sum_to_score(make_tender, profile, config, today):
    r = score_tender(make_tender(location="Karnataka"), profile, config, today)
    assert round(sum(c.points for c in r.components.values())) == r.score


# --- classification & ordering ---------------------------------------------

def test_near_miss_when_score_between_floor_and_threshold(make_tender, profile, today):
    cfg = ScoringConfig(match_threshold=101, near_miss_floor=0)
    assert score_tender(make_tender(), profile, cfg, today).status is Status.NEAR_MISS


def test_ineligible_but_relevant_tender_is_near_miss(make_tender, profile, config, today):
    t = make_tender(eligibility=Eligibility(min_turnover=10**10, min_years=0, certifications=[]))
    r = score_tender(t, profile, config, today)
    assert r.status is Status.NEAR_MISS
    assert r.potential_score >= config.near_miss_floor


def test_score_all_sorts_descending_with_id_tiebreak(make_tender, profile, config, today):
    a = make_tender(id="B")
    b = make_tender(id="A")
    c = make_tender(id="C", location="Punjab")
    results = score_all([a, b, c], profile, config, today)
    assert [r.tender.id for r in results] == ["A", "B", "C"]
