"""Build and render the daily digest (HTML, Markdown, plain text, unsent email file)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from email.message import EmailMessage
from email.utils import format_datetime
from datetime import datetime, timezone
from html import escape
from pathlib import Path

from .config import COMPONENTS, ScoringConfig
from .models import CompanyProfile, Tender, format_inr
from .scoring import ScoreResult, Status, score_all
from .state import SeenStore

LABELS = {
    "relevance": "Relevance",
    "location": "Location",
    "value": "Value",
    "eligibility": "Eligibility",
    "deadline": "Deadline",
    "emd": "EMD",
}


@dataclass
class Digest:
    date: date
    profile_name: str
    match_threshold: int
    near_miss_floor: int
    matches: list[ScoreResult] = field(default_factory=list)
    near_misses: list[ScoreResult] = field(default_factory=list)
    already_seen_count: int = 0
    expired_count: int = 0
    excluded_count: int = 0
    low_count: int = 0
    considered: int = 0

    @property
    def urgent_count(self) -> int:
        return sum(1 for r in self.matches if r.urgent)


def build_digest(
    tenders: list[Tender],
    profile: CompanyProfile,
    config: ScoringConfig,
    on: date,
    store: SeenStore,
    record: bool = True,
) -> Digest:
    visible = [t for t in tenders if t.published <= on]
    d = Digest(on, profile.name, config.match_threshold, config.near_miss_floor, considered=len(visible))
    for r in score_all(visible, profile, config, on):
        if r.status is Status.EXPIRED:
            d.expired_count += 1
        elif r.status is Status.EXCLUDED:
            d.excluded_count += 1
        elif r.status in (Status.MATCH, Status.NEAR_MISS):
            if not store.is_new(r.tender.id, on):
                d.already_seen_count += 1
            elif r.status is Status.MATCH:
                d.matches.append(r)
            else:
                d.near_misses.append(r)
        else:
            d.low_count += 1
    d.near_misses.sort(key=lambda r: (-r.potential_score, r.tender.id))
    if record:
        store.mark_seen([r.tender.id for r in d.matches + d.near_misses], on)
    return d


# --- shared wording --------------------------------------------------------------

def _days_text(r: ScoreResult) -> str:
    if r.days_left == 0:
        return "closes today"
    return f"{r.days_left} day{'s' if r.days_left != 1 else ''} left"


def _summary(d: Digest) -> str:
    n = len(d.matches)
    if n == 0:
        head = "No new matches today"
    else:
        head = f"{n} new match{'es' if n != 1 else ''}"
        if d.urgent_count:
            head += f", {d.urgent_count} closing within a week"
    return head + "."


def _footer_counts(d: Digest) -> str:
    return (
        f"{d.considered} tenders published by {d.date.isoformat()} were checked: "
        f"{len(d.matches)} new matches, {len(d.near_misses)} near misses, "
        f"{d.already_seen_count} already reported earlier, {d.expired_count} expired, "
        f"{d.excluded_count} excluded by keyword, {d.low_count} below {d.near_miss_floor}."
    )


def _near_miss_reason(r: ScoreResult) -> str:
    if r.hard_fails:
        return "; ".join(r.hard_fails)
    weakest = min(r.components.values(), key=lambda c: c.fraction - 0.0001 * c.weight)
    return f"Scored {r.score}, below the match threshold. Weakest area: {weakest.reason}"


# --- markdown / text -------------------------------------------------------------

def render_markdown(d: Digest) -> str:
    out = [f"# tenderradar digest {d.date.isoformat()}", "", f"For **{d.profile_name}**. {_summary(d)}", ""]
    out.append(f"## New matches (score {d.match_threshold}+)")
    out.append("")
    if not d.matches:
        out.append("No new matches today. Near misses below may still be worth a look.")
        out.append("")
    for r in d.matches:
        t = r.tender
        flag = " **URGENT**" if r.urgent else ""
        out.append(f"### {r.score}/100 - {t.title} ({t.id}){flag}")
        out.append("")
        out.append(f"- Issuer: {t.issuing_body}, {t.city + ', ' if t.city else ''}{t.location}")
        out.append(f"- Value {format_inr(t.estimated_value)}, EMD {format_inr(t.emd)}")
        out.append(f"- Deadline **{t.deadline.isoformat()}** ({_days_text(r)})")
        out.append(f"- Contact: {t.contact_email} / {t.contact_phone}")
        out.append("")
        out.append("| Component | Points | Why |")
        out.append("|---|---:|---|")
        for name in COMPONENTS:
            c = r.components[name]
            out.append(f"| {LABELS[name]} | {c.points:.1f} / {100 * c.weight / sum(x.weight for x in r.components.values()):.0f} | {c.reason} |")
        out.append("")
    out.append("## Near misses")
    out.append("")
    if not d.near_misses:
        out.append("None today.")
    for r in d.near_misses:
        t = r.tender
        flag = " URGENT" if r.urgent else ""
        out.append(
            f"- **{t.title}** ({t.id}), score {r.score} (potential {r.potential_score}), "
            f"deadline {t.deadline.isoformat()}{flag}. Why not: {_near_miss_reason(r)}"
        )
    out += ["", "---", "", _footer_counts(d), "", "Generated locally by tenderradar. This file was not emailed.", ""]
    return "\n".join(out)


def render_text(d: Digest) -> str:
    lines = [f"tenderradar digest {d.date.isoformat()}", f"For {d.profile_name}. {_summary(d)}", ""]
    lines.append(f"NEW MATCHES (score {d.match_threshold}+)")
    if not d.matches:
        lines.append("  No new matches today.")
    for i, r in enumerate(d.matches, 1):
        t = r.tender
        lines.append(f"{i:>2}. [{r.score:>3}] {t.title} ({t.id}){'  URGENT' if r.urgent else ''}")
        lines.append(f"      {t.issuing_body}, {t.location}. Value {format_inr(t.estimated_value)}, EMD {format_inr(t.emd)}")
        lines.append(f"      Deadline {t.deadline.isoformat()} ({_days_text(r)})")
        for name in COMPONENTS:
            c = r.components[name]
            lines.append(f"        {LABELS[name]:<11} {c.points:5.1f}  {c.reason}")
    lines += ["", "NEAR MISSES"]
    if not d.near_misses:
        lines.append("  None today.")
    for r in d.near_misses:
        t = r.tender
        lines.append(f"  - {t.title} ({t.id}) score {r.score}, potential {r.potential_score}{'  URGENT' if r.urgent else ''}")
        lines.append(f"    Why not: {_near_miss_reason(r)}")
    lines += ["", _footer_counts(d), "Generated locally by tenderradar. Not emailed.", ""]
    return "\n".join(lines)


# --- html ------------------------------------------------------------------------

_CSS = """
:root{--paper:#EEF1F4;--sheet:#FFFFFF;--ink:#1B2A3A;--muted:#5A6878;--rule:#D3DAE2;
--urgent:#F2B705;--fail:#B3261E;
--c-relevance:#2F5DA8;--c-location:#3B8B5A;--c-value:#B08A12;--c-eligibility:#7A4FA0;--c-deadline:#C2581C;--c-emd:#5C6B7A}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:16px/1.55 "Segoe UI",system-ui,-apple-system,sans-serif}
.wrap{max-width:780px;margin:0 auto;padding:40px 24px 64px}
.num,h1,h2,.score,.days{font-family:Bahnschrift,"DIN Alternate","Arial Narrow",sans-serif;font-variant-numeric:tabular-nums}
header{padding-bottom:24px;border-bottom:3px solid var(--ink);margin-bottom:32px}
h1{font-size:44px;line-height:1.05;font-weight:600;margin:0 0 4px;letter-spacing:-.5px;font-stretch:condensed}
.for{color:var(--muted);margin:0 0 16px}
.summary{font-size:22px;margin:0}
h2{font-size:24px;font-weight:600;margin:40px 0 4px}
.hint{color:var(--muted);margin:0 0 16px;font-size:15px}
.legend{display:flex;flex-wrap:wrap;gap:6px 16px;font-size:13px;color:var(--muted);margin:0 0 16px;padding:0;list-style:none}
.legend li::before{content:"";display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px;background:var(--sw);vertical-align:-1px}
.tender{display:grid;grid-template-columns:72px 1fr 64px;gap:0 20px;background:var(--sheet);padding:20px 20px 16px;margin:0 0 12px;border-left:6px solid transparent;border-radius:3px}
.tender.urgent{border-left-color:var(--urgent)}
.tender>*{min-width:0}
.title,.meta{overflow-wrap:anywhere}
.ref{white-space:nowrap}
.days{text-align:center;line-height:1}
.days b{display:block;font-size:40px;font-weight:600}
.days span{font-size:12px;color:var(--muted)}
.tender.urgent .days b{color:#8A6500}
.title{font-size:18px;font-weight:600;margin:0 0 4px;line-height:1.3}
.meta{margin:0;color:var(--muted);font-size:14px}
.meta strong{color:var(--ink);font-weight:600}
.flag{display:inline-block;background:var(--urgent);color:var(--ink);font-size:12px;font-weight:700;padding:1px 8px;border-radius:2px;margin-left:6px;vertical-align:2px}
.score{text-align:right;font-size:36px;font-weight:600;line-height:1}
.score small{display:block;font-size:12px;color:var(--muted);font-weight:400}
.bar{grid-column:2/4;display:flex;height:10px;margin:14px 0 0;background:var(--paper);border-radius:2px;overflow:hidden}
.bar i{display:block;height:100%}
details{grid-column:2/4;margin-top:8px;font-size:14px}
summary{cursor:pointer;color:var(--c-relevance);font-weight:600}
summary:focus-visible,a:focus-visible{outline:3px solid var(--urgent);outline-offset:2px}
.why{width:100%;border-collapse:collapse;margin-top:8px}
.why td{padding:5px 8px 5px 0;border-top:1px solid var(--rule);vertical-align:top}
.why td.pts{white-space:nowrap;text-align:right;font-family:Bahnschrift,sans-serif;font-variant-numeric:tabular-nums}
.why td.name{white-space:nowrap}
.why td.name::before{content:"";display:inline-block;width:8px;height:8px;border-radius:2px;margin-right:6px;background:var(--sw)}
.misses{list-style:none;margin:0;padding:0}
.misses li{background:var(--sheet);padding:14px 20px;margin-bottom:8px;border-radius:3px;display:grid;grid-template-columns:1fr auto;gap:2px 16px}
.misses li.urgent{box-shadow:inset 6px 0 0 var(--urgent)}
.misses .title{font-size:16px}
.misses .potential{font-family:Bahnschrift,sans-serif;color:var(--muted);text-align:right;font-size:14px}
.misses .reason{grid-column:1/3;margin:2px 0 0;font-size:14px}
.misses .reason b{color:var(--fail)}
.empty{background:var(--sheet);padding:20px;border-radius:3px}
footer{margin-top:48px;padding-top:16px;border-top:1px solid var(--rule);color:var(--muted);font-size:13px}
@media (max-width:560px){h1{font-size:34px}.tender{grid-template-columns:52px 1fr;padding:16px}
.score{grid-column:2;text-align:left;font-size:28px;margin-top:8px}.score small{display:inline;margin-left:6px}
.bar,details{grid-column:1/3}.days b{font-size:30px}}
@media (prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important}}
"""


def _bar(r: ScoreResult) -> str:
    segs = "".join(
        f'<i style="width:{r.components[n].points:.2f}%;background:var(--c-{n})" title="{LABELS[n]} {r.components[n].points:.1f}"></i>'
        for n in COMPONENTS
    )
    return f'<div class="bar" role="img" aria-label="Score breakdown: {escape(_bar_label(r))}">{segs}</div>'


def _bar_label(r: ScoreResult) -> str:
    return ", ".join(f"{LABELS[n]} {r.components[n].points:.0f}" for n in COMPONENTS)


def _match_html(r: ScoreResult) -> str:
    t = r.tender
    total_w = sum(c.weight for c in r.components.values())
    rows = "".join(
        f'<tr><td class="name" style="--sw:var(--c-{n})">{LABELS[n]}</td>'
        f'<td class="pts">{r.components[n].points:.1f} of {100 * r.components[n].weight / total_w:.0f}</td>'
        f"<td>{escape(r.components[n].reason)}</td></tr>"
        for n in COMPONENTS
    )
    where = escape(f"{t.city}, {t.location}" if t.city else t.location)
    flag = '<span class="flag">Closes soon</span>' if r.urgent else ""
    days = "0" if r.days_left == 0 else str(r.days_left)
    day_word = "today" if r.days_left == 0 else ("day left" if r.days_left == 1 else "days left")
    return f"""
<article class="tender{' urgent' if r.urgent else ''}" id="{escape(t.id)}">
  <div class="days"><b>{days}</b><span>{day_word}</span></div>
  <div>
    <p class="title">{escape(t.title)}{flag}</p>
    <p class="meta">{escape(t.issuing_body)}, {where}</p>
    <p class="meta">Value <strong>{escape(format_inr(t.estimated_value))}</strong>, EMD <strong>{escape(format_inr(t.emd))}</strong>, due <strong>{t.deadline.strftime('%d %b %Y')}</strong>, <span class="ref">ref {escape(t.id)}</span></p>
  </div>
  <div class="score">{r.score}<small>of 100</small></div>
  {_bar(r)}
  <details><summary>Why this score</summary>
    <table class="why">{rows}</table>
    <p class="meta">Contact {escape(t.contact_email)}, {escape(t.contact_phone)}</p>
  </details>
</article>"""


def _miss_html(r: ScoreResult) -> str:
    t = r.tender
    label = "Not eligible" if r.hard_fails else "Below threshold"
    side = f"{r.score} now, {r.potential_score} if eligible" if r.hard_fails else f"{r.score} of 100"
    due = f"due {t.deadline.strftime('%d %b')}" + (", closes soon" if r.urgent else "")
    return f"""
<li class="{'urgent' if r.urgent else ''}">
  <p class="title">{escape(t.title)}</p>
  <span class="potential">{side}</span>
  <p class="meta">{escape(t.issuing_body)}, {escape(t.location)}, {escape(due)}, <span class="ref">ref {escape(t.id)}</span></p>
  <p class="reason"><b>{label}:</b> {escape(_near_miss_reason(r))}</p>
</li>"""


def render_html(d: Digest) -> str:
    legend = "".join(f'<li style="--sw:var(--c-{n})">{LABELS[n]}</li>' for n in COMPONENTS)
    matches = "".join(_match_html(r) for r in d.matches) or (
        '<p class="empty">No new matches today. Check the near misses below, or lower '
        "<code>match_threshold</code> in config/scoring.yaml.</p>"
    )
    misses = (
        '<ul class="misses">' + "".join(_miss_html(r) for r in d.near_misses) + "</ul>"
        if d.near_misses else '<p class="empty">No near misses today.</p>'
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>tenderradar digest {d.date.isoformat()}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="wrap">
<header>
  <h1>{d.date.strftime('%A')} {d.date.day} {d.date.strftime('%B %Y')}</h1>
  <p class="for">Tender digest for {escape(d.profile_name)}, {d.date.isoformat()}</p>
  <p class="summary">{escape(_summary(d))}</p>
</header>
<main>
<section aria-labelledby="m">
  <h2 id="m">New matches</h2>
  <p class="hint">Scored {d.match_threshold} or more. Amber edge means it closes within a week.</p>
  <ul class="legend" aria-label="Score colours">{legend}</ul>
  {matches}
</section>
<section aria-labelledby="n">
  <h2 id="n">Near misses</h2>
  <p class="hint">Relevant tenders that failed a rule or scored between {d.near_miss_floor} and {d.match_threshold - 1}.</p>
  {misses}
</section>
</main>
<footer>
  <p>{escape(_footer_counts(d))}</p>
  <p>Generated locally by tenderradar from sample data. This digest was written to a file and not emailed.</p>
</footer>
</div>
</body>
</html>
"""


# --- files -----------------------------------------------------------------------

def build_email(d: Digest, email_to: str, email_from: str) -> EmailMessage:
    msg = EmailMessage()
    msg["Subject"] = f"tenderradar digest {d.date.isoformat()} ({len(d.matches)} new matches)"
    msg["From"] = email_from
    msg["To"] = email_to
    msg["Date"] = format_datetime(datetime(d.date.year, d.date.month, d.date.day, 7, 0, tzinfo=timezone.utc))
    msg["X-Tenderradar-Not-Sent"] = "true"
    msg.set_content(render_text(d))
    msg.add_alternative(render_html(d), subtype="html")
    return msg


def write_digest(d: Digest, out_dir: str | Path, email_to: str, email_from: str) -> dict[str, Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    stamp = d.date.isoformat()
    paths = {
        "html": out / f"digest-{stamp}.html",
        "markdown": out / f"digest-{stamp}.md",
        "text": out / f"digest-{stamp}.txt",
        "email": out / f"email-{stamp}.eml",
    }
    paths["html"].write_text(render_html(d), encoding="utf-8")
    paths["markdown"].write_text(render_markdown(d), encoding="utf-8")
    paths["text"].write_text(render_text(d), encoding="utf-8")
    paths["email"].write_text(build_email(d, email_to, email_from).as_string(), encoding="utf-8")
    return paths
