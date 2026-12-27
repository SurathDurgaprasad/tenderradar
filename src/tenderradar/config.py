"""Scoring configuration (weights and thresholds live in YAML, not code)."""
from __future__ import annotations

from dataclasses import dataclass, field, fields
from pathlib import Path

import yaml

COMPONENTS = ("relevance", "location", "value", "eligibility", "deadline", "emd")


def _default_weights() -> dict[str, float]:
    return {"relevance": 35, "location": 15, "value": 15, "eligibility": 15, "deadline": 10, "emd": 10}


@dataclass(frozen=True)
class ScoringConfig:
    weights: dict[str, float] = field(default_factory=_default_weights)
    match_threshold: int = 70
    near_miss_floor: int = 40
    # Relevance
    relevance_saturation: int = 3        # keyword hits needed for full keyword credit
    keyword_share: float = 0.7           # share of relevance from keyword hits (rest is TF-IDF)
    tfidf_full_at: float = 0.35          # cosine similarity that earns full TF-IDF credit
    min_relevance: float = 0.2           # below this, score is clamped under the near-miss floor
    # Location
    nearby_fraction: float = 0.5
    pan_india_fraction: float = 0.75
    # Deadline
    min_days_to_prepare: int = 7         # fewer days left than this is penalised
    urgent_days: int = 7                 # highlighted in the digest
    # Hard-fail switches
    emd_over_budget_hard_fail: bool = True
    value_above_max_hard_fail: bool = False

    def __post_init__(self) -> None:
        unknown = set(self.weights) - set(COMPONENTS)
        if unknown:
            raise ValueError(f"Unknown weight(s): {sorted(unknown)}")
        missing = set(COMPONENTS) - set(self.weights)
        if missing:
            raise ValueError(f"Missing weight(s): {sorted(missing)}")
        if any(w < 0 for w in self.weights.values()):
            raise ValueError("Weights must be non-negative")
        if sum(self.weights.values()) <= 0:
            raise ValueError("At least one weight must be positive")
        if self.near_miss_floor > self.match_threshold:
            raise ValueError("near_miss_floor must not exceed match_threshold")


def load_scoring_config(path: str | Path) -> ScoringConfig:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    allowed = {f.name for f in fields(ScoringConfig)}
    unknown = set(data) - allowed
    if unknown:
        raise ValueError(f"Unknown scoring config key(s): {sorted(unknown)}")
    return ScoringConfig(**data)
