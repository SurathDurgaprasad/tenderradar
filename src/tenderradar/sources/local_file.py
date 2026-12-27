"""Read tenders from a local JSON or CSV file."""
from __future__ import annotations

import csv
import json
from datetime import date
from pathlib import Path

from ..models import Eligibility, Tender
from .base import SourceError, TenderSource

_REQUIRED = ("id", "title", "issuing_body", "category", "location", "published", "deadline")


def _num(v):
    if v is None or (isinstance(v, str) and v.strip() == ""):
        return None
    return float(v)


class LocalFileSource(TenderSource):
    name = "local"

    def __init__(self, path: str | Path):
        self.path = Path(path)

    def fetch(self) -> list[Tender]:
        if not self.path.exists():
            raise SourceError(f"Tender file not found: {self.path}")
        suffix = self.path.suffix.lower()
        if suffix == ".json":
            rows = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(rows, dict):
                rows = rows.get("tenders", [])
        elif suffix == ".csv":
            with self.path.open(newline="", encoding="utf-8") as fh:
                rows = [self._csv_row(r) for r in csv.DictReader(fh)]
        else:
            raise SourceError(f"Unsupported tender file type: {suffix}")
        return [self._to_tender(r) for r in rows]

    @staticmethod
    def _csv_row(r: dict) -> dict:
        certs = [c.strip() for c in (r.pop("certifications", "") or "").split(";") if c.strip()]
        r["eligibility"] = {
            "min_turnover": _num(r.pop("min_turnover", None)) or 0,
            "min_years": int(_num(r.pop("min_years", None)) or 0),
            "certifications": certs,
        }
        return r

    def _to_tender(self, r: dict) -> Tender:
        tid = r.get("id", "<no id>")
        missing = [k for k in _REQUIRED if not r.get(k)]
        if missing:
            raise SourceError(f"Tender {tid} is missing field(s): {', '.join(missing)}")
        try:
            e = r.get("eligibility") or {}
            return Tender(
                id=str(r["id"]),
                title=r["title"],
                issuing_body=r["issuing_body"],
                category=r["category"],
                location=r["location"],
                city=r.get("city", "") or "",
                estimated_value=_num(r.get("estimated_value")),
                emd=_num(r.get("emd")),
                published=date.fromisoformat(r["published"]),
                deadline=date.fromisoformat(r["deadline"]),
                eligibility=Eligibility(
                    min_turnover=float(e.get("min_turnover") or 0),
                    min_years=int(e.get("min_years") or 0),
                    certifications=list(e.get("certifications") or []),
                ),
                description=r.get("description", "") or "",
                contact_email=r.get("contact_email", "") or "",
                contact_phone=r.get("contact_phone", "") or "",
                source=f"local:{self.path.name}",
            )
        except (ValueError, TypeError) as exc:
            raise SourceError(f"Tender {tid} is invalid: {exc}") from exc
