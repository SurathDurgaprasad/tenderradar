"""Explainable 0-100 scoring of a tender against a company profile.

Each component yields a fraction in [0, 1] plus a human-readable reason. The
score is the weight-normalised sum of fractions. Hard fails (eligibility, EMD
over budget, optionally value over max) force the score to 0 but the
"potential" score is kept so relevant-but-ineligible tenders can be shown as
near misses. Expired tenders and tenders with excluded keywords are excluded.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import Enum

from .config import COMPONENTS, ScoringConfig
from .models import CompanyProfile, Tender, format_inr
from .text import TfidfModel, find_phrases

PAN_INDIA = {"pan-india", "pan india", "all india", "all-india", "any", "multiple states"}


class Status(str, Enum):
    MATCH = "match"
    NEAR_MISS = "near_miss"
    LOW = "low"
    INELIGIBLE = "ineligible"
    EXPIRED = "expired"
    EXCLUDED = "excluded"


@dataclass(frozen=True)
class Component:
    name: str
    fraction: float
    weight: float
    points: float
    reason: str


@dataclass
class ScoreResult:
    tender: Tender
    score: int
    potential_score: int
    status: Status
    components: dict[str, Component]
    reasons: list[str]
    hard_fails: list[str] = field(default_factory=list)
    days_left: int = 0
    urgent: bool = False
    matched_keywords: list[str] = field(default_factory=list)

    @property
    def headline_reason(self) -> str:
        if self.hard_fails:
            return "; ".join(self.hard_fails)
        return self.reasons[0] if self.reasons else ""


def _norm(s: str) -> str:
    return s.strip().lower()


# --- components --------------------------------------------------------------

def _relevance(t: Tender, p: CompanyProfile, cfg: ScoringConfig, model: TfidfModel):
    hits = find_phrases(p.capabilities, t.text)
    coverage = min(1.0, len(hits) / max(1, cfg.relevance_saturation))
    cos = model.cosine(" ".join(p.capabilities), t.text)
    tfidf = min(1.0, cos / cfg.tfidf_full_at) if cfg.tfidf_full_at > 0 else 0.0
    frac = cfg.keyword_share * coverage + (1 - cfg.keyword_share) * tfidf
    if hits:
        reason = f"Matches {len(hits)} capability keyword(s): {', '.join(hits)} (TF-IDF similarity {cos:.2f})"
    else:
        reason = f"No capability keywords found (TF-IDF similarity {cos:.2f})"
    return frac, reason, hits


def _location(t: Tender, p: CompanyProfile, cfg: ScoringConfig):
    loc = _norm(t.location)
    if loc in {_norm(s) for s in p.states_served}:
        return 1.0, f"{t.location} is a served state"
    if loc in PAN_INDIA:
        return cfg.pan_india_fraction, f"{t.location} tender: executable from served states"
    if loc in {_norm(s) for s in p.nearby_states}:
        return cfg.nearby_fraction, f"{t.location} is a nearby (not primary) state"
    return 0.0, f"{t.location} is outside the served regions"


def _value(t: Tender, p: CompanyProfile, cfg: ScoringConfig):
    """Returns (fraction, reason, hard_fail_or_None)."""
    v = t.estimated_value
    band = f"{format_inr(p.min_contract_value)}-{format_inr(p.max_contract_value)}"
    if v is None:
        return 0.5, "Estimated value not disclosed (neutral)", None
    if p.min_contract_value <= v <= p.max_contract_value:
        return 1.0, f"Value {format_inr(v)} is within target band {band}", None
    if v < p.min_contract_value:
        frac = max(0.0, v / p.min_contract_value) if p.min_contract_value else 1.0
        return frac, f"Value {format_inr(v)} is below minimum {format_inr(p.min_contract_value)}", None
    frac = p.max_contract_value / v
    reason = f"Value {format_inr(v)} exceeds maximum {format_inr(p.max_contract_value)}"
    hard = reason if cfg.value_above_max_hard_fail else None
    return (0.0 if hard else frac), reason, hard


def _eligibility(t: Tender, p: CompanyProfile):
    e = t.eligibility
    fails = []
    if p.turnover < e.min_turnover:
        fails.append(f"Turnover {format_inr(p.turnover)} is below required {format_inr(e.min_turnover)}")
    if p.years_in_business < e.min_years:
        fails.append(f"{p.years_in_business} years in business; {e.min_years} years required")
    held = {_norm(c) for c in p.certifications}
    missing = [c for c in e.certifications if _norm(c) not in held]
    if missing:
        fails.append(f"Missing certification(s): {', '.join(missing)}")
    if fails:
        return 0.0, "Not eligible: " + "; ".join(fails), fails
    certs = ", ".join(e.certifications) if e.certifications else "none required"
    return 1.0, (
        f"Eligible: turnover {format_inr(p.turnover)} >= {format_inr(e.min_turnover)}, "
        f"{p.years_in_business} >= {e.min_years} years, certifications: {certs}"
    ), []


def _deadline(days_left: int, cfg: ScoringConfig):
    n = cfg.min_days_to_prepare
    if days_left == 0:
        return 0.0, f"Closes today - penalised (needs {n} days to prepare)"
    if days_left >= n:
        return 1.0, f"{days_left} days left (>= {n} needed)"
    return days_left / n, f"Only {days_left} day(s) left - penalised (needs {n} days to prepare)"


def _emd(t: Tender, p: CompanyProfile, cfg: ScoringConfig):
    if not t.emd:
        return 1.0, "No EMD required (or exempt)", None
    if t.emd <= p.emd_budget:
        return 1.0, f"EMD {format_inr(t.emd)} within budget {format_inr(p.emd_budget)}", None
    reason = f"EMD {format_inr(t.emd)} exceeds budget {format_inr(p.emd_budget)}"
    return 0.0, reason, (reason if cfg.emd_over_budget_hard_fail else None)


# --- main entry points -----------------------------------------------------------

def score_tender(
    tender: Tender,
    profile: CompanyProfile,
    config: ScoringConfig,
    today: date,
    model: TfidfModel | None = None,
) -> ScoreResult:
    model = model or TfidfModel([tender.text])
    days_left = (tender.deadline - today).days
    hard_fails: list[str] = []

    rel_f, rel_r, hits = _relevance(tender, profile, config, model)
    loc_f, loc_r = _location(tender, profile, config)
    val_f, val_r, val_hard = _value(tender, profile, config)
    eli_f, eli_r, eli_fails = _eligibility(tender, profile)
    dl_f, dl_r = _deadline(max(days_left, 0), config)
    emd_f, emd_r, emd_hard = _emd(tender, profile, config)
    hard_fails.extend(eli_fails)
    if emd_hard:
        hard_fails.append(emd_hard)
    if val_hard:
        hard_fails.append(val_hard)

    raw = {
        "relevance": (rel_f, rel_r),
        "location": (loc_f, loc_r),
        "value": (val_f, val_r),
        "eligibility": (eli_f, eli_r),
        "deadline": (dl_f, dl_r),
        "emd": (emd_f, emd_r),
    }
    total_w = sum(config.weights.values())
    components = {}
    for name in COMPONENTS:
        frac, reason = raw[name]
        frac = min(1.0, max(0.0, frac))
        w = config.weights[name]
        components[name] = Component(name, frac, w, 100.0 * w * frac / total_w, reason)

    potential = round(sum(c.points for c in components.values()))
    reasons = [c.reason for c in components.values()]

    # Relevance gate: an off-topic tender can never surface as a match or near miss.
    if config.weights["relevance"] > 0 and rel_f < config.min_relevance:
        cap = max(0, config.near_miss_floor - 1)
        if potential > cap:
            reasons.insert(0, f"Clamped to {cap}: relevance {rel_f:.2f} below minimum {config.min_relevance:.2f}")
            potential = cap

    excluded = find_phrases(profile.excluded_keywords, tender.text)
    if days_left < 0:
        status, score = Status.EXPIRED, 0
        reasons.insert(0, f"Expired: deadline {tender.deadline.isoformat()} has passed")
    elif excluded:
        status, score = Status.EXCLUDED, 0
        reasons.insert(0, "Excluded: contains excluded keyword(s) " + ", ".join(f"'{k}'" for k in excluded))
    elif hard_fails:
        score = 0
        status = Status.NEAR_MISS if potential >= config.near_miss_floor else Status.INELIGIBLE
        reasons.insert(0, f"Hard fail (score 0, would have been {potential}): " + "; ".join(hard_fails))
    else:
        score = potential
        if score >= config.match_threshold:
            status = Status.MATCH
        elif score >= config.near_miss_floor:
            status = Status.NEAR_MISS
            reasons.insert(0, f"Below match threshold: {score} < {config.match_threshold}")
        else:
            status = Status.LOW

    return ScoreResult(
        tender=tender,
        score=score,
        potential_score=potential,
        status=status,
        components=components,
        reasons=reasons,
        hard_fails=hard_fails,
        days_left=days_left,
        urgent=0 <= days_left <= config.urgent_days,
        matched_keywords=hits,
    )


def score_all(tenders, profile: CompanyProfile, config: ScoringConfig, today: date) -> list[ScoreResult]:
    tenders = list(tenders)
    model = TfidfModel([t.text for t in tenders])
    results = [score_tender(t, profile, config, today, model) for t in tenders]
    results.sort(key=lambda r: (-r.score, -r.potential_score, r.tender.id))
    return results
