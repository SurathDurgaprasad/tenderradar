"""Load and validate the company profile YAML."""
from __future__ import annotations

from pathlib import Path

import yaml

from .models import CompanyProfile


class ProfileError(ValueError):
    pass


_REQUIRED = {
    "name": str,
    "capabilities": list,
    "excluded_keywords": list,
    "states_served": list,
    "min_contract_value": (int, float),
    "max_contract_value": (int, float),
    "turnover": (int, float),
    "years_in_business": int,
    "certifications": list,
    "emd_budget": (int, float),
}


def load_profile(path: str | Path) -> CompanyProfile:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    for key, typ in _REQUIRED.items():
        if key not in data:
            raise ProfileError(f"Profile is missing required field '{key}'")
        if not isinstance(data[key], typ):
            raise ProfileError(f"Profile field '{key}' has the wrong type")
    if data["min_contract_value"] > data["max_contract_value"]:
        raise ProfileError("min_contract_value must not exceed max_contract_value")
    return CompanyProfile(
        name=data["name"],
        capabilities=[str(x) for x in data["capabilities"]],
        excluded_keywords=[str(x) for x in data["excluded_keywords"]],
        states_served=[str(x) for x in data["states_served"]],
        nearby_states=[str(x) for x in data.get("nearby_states") or []],
        min_contract_value=float(data["min_contract_value"]),
        max_contract_value=float(data["max_contract_value"]),
        turnover=float(data["turnover"]),
        years_in_business=int(data["years_in_business"]),
        certifications=[str(x) for x in data["certifications"]],
        emd_budget=float(data["emd_budget"]),
        contact_email=str(data.get("contact_email", "")),
    )
