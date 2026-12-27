"""Source adapter interface.

A future adapter (e.g. an authorised API feed) implements ``fetch`` and returns
``Tender`` objects. Adapters must not be used to scrape portals without
permission; tests must mock any adapter that touches the network.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

from ..models import Tender


class SourceError(RuntimeError):
    pass


class TenderSource(ABC):
    name: str = "abstract"

    @abstractmethod
    def fetch(self) -> list[Tender]:
        """Return all tenders currently available from this source."""
