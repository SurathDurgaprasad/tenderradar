"""Tender source adapters. Only a local-file adapter ships; no portal scraping."""
from .base import SourceError, TenderSource
from .local_file import LocalFileSource

__all__ = ["SourceError", "TenderSource", "LocalFileSource"]
