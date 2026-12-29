"""Core data types."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


@dataclass(frozen=True)
class Eligibility:
    min_turnover: float = 0
    min_years: int = 0
    certifications: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Tender:
    id: str
    title: str
    issuing_body: str
    category: str
    location: str
    estimated_value: float | None
    emd: float | None
    published: date
    deadline: date
    eligibility: Eligibility
    description: str = ""
    city: str = ""
    contact_email: str = ""
    contact_phone: str = ""
    source: str = ""

    @property
    def text(self) -> str:
        """Text used for relevance matching."""
        return f"{self.title}. {self.category}. {self.description}"


@dataclass(frozen=True)
class CompanyProfile:
    name: str
    capabilities: list[str]
    excluded_keywords: list[str]
    states_served: list[str]
    nearby_states: list[str]
    min_contract_value: float
    max_contract_value: float
    turnover: float
    years_in_business: int
    certifications: list[str]
    emd_budget: float
    contact_email: str = ""


def format_inr(value: float | None) -> str:
    """Format rupees in lakh/crore notation, e.g. 2500000 -> 'Rs 25.00 L'."""
    if value is None:
        return "not disclosed"
    if value >= 10_000_000:
        return f"₹{value / 10_000_000:.2f} Cr"
    if value >= 100_000:
        return f"₹{value / 100_000:.2f} L"
    return f"₹{value:,.0f}"
