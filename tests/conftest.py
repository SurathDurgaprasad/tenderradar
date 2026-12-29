"""Shared fixtures. All data here is invented for tests."""
from __future__ import annotations

import socket
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from tenderradar.config import ScoringConfig
from tenderradar.models import CompanyProfile, Eligibility, Tender

TODAY = date(2026, 12, 27)
ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Any attempt to open a socket fails the test: tests make no network calls."""

    def guard(*args, **kwargs):
        raise AssertionError("Network access attempted during tests")

    monkeypatch.setattr(socket, "socket", guard)
    monkeypatch.setattr(socket, "create_connection", guard)


@pytest.fixture
def today() -> date:
    return TODAY


@pytest.fixture
def profile() -> CompanyProfile:
    return CompanyProfile(
        name="Testline Electricals (fictional)",
        capabilities=["cctv", "structured cabling", "electrical wiring", "networking", "ups"],
        excluded_keywords=["civil construction", "catering"],
        states_served=["Telangana", "Andhra Pradesh"],
        nearby_states=["Karnataka"],
        min_contract_value=500_000,
        max_contract_value=20_000_000,
        turnover=35_000_000,
        years_in_business=6,
        certifications=["ISO 9001", "Electrical Contractor Licence Class A"],
        emd_budget=300_000,
    )


@pytest.fixture
def config() -> ScoringConfig:
    return ScoringConfig()


@pytest.fixture
def make_tender():
    base = Tender(
        id="T-TEST-001",
        title="Supply and installation of CCTV and structured cabling",
        issuing_body="Testpur Municipal Board (fictional)",
        category="IT & Electrical",
        location="Telangana",
        city="Testpur",
        estimated_value=2_500_000,
        emd=50_000,
        published=date(2026, 12, 26),
        deadline=date(2027, 1, 20),
        eligibility=Eligibility(min_turnover=10_000_000, min_years=3, certifications=["ISO 9001"]),
        description="CCTV cameras, networking switches, UPS and electrical wiring for 12 offices.",
    )

    def _make(**overrides) -> Tender:
        elig = overrides.pop("eligibility", None)
        t = replace(base, **overrides)
        if elig is not None:
            t = replace(t, eligibility=elig)
        return t

    return _make


@pytest.fixture
def root() -> Path:
    return ROOT
