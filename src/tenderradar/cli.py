"""Command-line interface: `tenderradar digest|score|list|export`."""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date
from pathlib import Path

from .config import COMPONENTS, load_scoring_config
from .digest import build_digest, digest_to_dict, write_digest
from .models import format_inr
from .profile import ProfileError, load_profile
from .scoring import score_all
from .sources import LocalFileSource, SourceError
from .state import SeenStore


def _iso_date(s: str) -> date:
    try:
        return date.fromisoformat(s)
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid date '{s}', expected YYYY-MM-DD") from None


def _env(name: str, default: str) -> str:
    return os.environ.get(name) or default


def _common(p: argparse.ArgumentParser, state: bool = False) -> None:
    p.add_argument("--date", type=_iso_date, default=date.today(), help="run date, YYYY-MM-DD (default: today)")
    p.add_argument("--profile", default=_env("TENDERRADAR_PROFILE", "config/profile.yaml"))
    p.add_argument("--config", default=_env("TENDERRADAR_SCORING", "config/scoring.yaml"))
    p.add_argument("--data", default=_env("TENDERRADAR_DATA", "data/tenders.json"), help=".json or .csv tender file")
    p.add_argument("--state", default=_env("TENDERRADAR_STATE", "state/seen.sqlite3"), help="SQLite dedup state")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="tenderradar", description="Explainable tender matching (local sample data).")
    sub = ap.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("digest", help="write the daily digest (HTML, Markdown, text, unsent .eml)")
    _common(d)
    d.add_argument("--out", default=_env("TENDERRADAR_OUT", "out"))
    d.add_argument("--no-record", action="store_true", help="do not mark tenders as seen (dry run)")

    s = sub.add_parser("score", help="explain the score of one tender")
    _common(s)
    s.add_argument("--id", required=True)

    l = sub.add_parser("list", help="score every tender published by --date")
    _common(l)

    e = sub.add_parser("export", help="write the digest as JSON for the web demo (never records state)")
    _common(e)
    e.add_argument("--out", default="site/data/sample-digest.json", help="JSON file to write")
    return ap


def _load(args):
    return (
        LocalFileSource(args.data).fetch(),
        load_profile(args.profile),
        load_scoring_config(args.config),
    )


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (ValueError, OSError):
                pass
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as exc:
        return int(exc.code or 0)

    try:
        tenders, profile, cfg = _load(args)
    except (SourceError, ProfileError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.cmd == "digest":
        with SeenStore(args.state) as store:
            d = build_digest(tenders, profile, cfg, args.date, store, record=not args.no_record)
        paths = write_digest(
            d, args.out,
            email_to=_env("TENDERRADAR_DIGEST_TO", "bids@example.com"),
            email_from=_env("TENDERRADAR_DIGEST_FROM", "tenderradar@example.com"),
        )
        print(f"{len(d.matches)} new matches, {len(d.near_misses)} near misses, "
              f"{d.already_seen_count} already seen, {d.expired_count} expired, {d.excluded_count} excluded.")
        for kind, path in paths.items():
            print(f"  {kind:<8} {path}")
        print("Email body written to file only; nothing was sent.")
        return 0

    if args.cmd == "export":
        # A fresh in-memory store: the export shows the full day and never touches saved state.
        with SeenStore(":memory:") as store:
            d = build_digest(tenders, profile, cfg, args.date, store, record=False)
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(digest_to_dict(d, profile), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"{len(d.matches)} matches and {len(d.near_misses)} near misses written to {out}")
        return 0

    visible = [t for t in tenders if t.published <= args.date]
    results = score_all(visible, profile, cfg, args.date)

    if args.cmd == "score":
        found = [r for r in results if r.tender.id == args.id]
        if not found:
            print(f"error: no tender '{args.id}' published by {args.date}", file=sys.stderr)
            return 1
        r = found[0]
        t = r.tender
        print(f"{t.id}  {t.title}")
        print(f"  {t.issuing_body}, {t.location}; value {format_inr(t.estimated_value)}, EMD {format_inr(t.emd)}, deadline {t.deadline} ({r.days_left} days)")
        print(f"  score {r.score}/100  (potential {r.potential_score})  status {r.status.value}")
        for name in COMPONENTS:
            c = r.components[name]
            print(f"    {name:<11} {c.points:5.1f}  {c.reason}")
        for reason in r.reasons[: len(r.reasons) - len(COMPONENTS)]:
            print(f"  note: {reason}")
        return 0

    for r in results:
        print(f"{r.score:>3}  {r.status.value:<10} {r.tender.id:<14} {r.tender.title}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
