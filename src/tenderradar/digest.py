"""Build and render the daily digest (HTML, Markdown, plain text, unsent email file)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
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
    urgent_days: int = 7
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
    d = Digest(on, profile.name, config.match_threshold, config.near_miss_floor,
               urgent_days=config.urgent_days, considered=len(visible))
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
    out += ["", "---", "", AUTHORITATIVE, "", _footer_counts(d), "", "Generated locally by tenderradar. This file was not emailed.", ""]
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
    lines += ["", AUTHORITATIVE, _footer_counts(d), "Generated locally by tenderradar. Not emailed.", ""]
    return "\n".join(lines)


# --- html ------------------------------------------------------------------------
# One self-contained page with no external assets and no JavaScript, so it also works as the
# HTML part of the email. The look follows the TenderRadar product page: a ledger-green
# masthead with a 30-day deadline strip, slab-serif numbers, and bid slips on pale sage paper.

_LIGHT = """--paper:#EDF2EA;--sheet:#F9FBF6;--ink:#14231D;--muted:#4A5D54;--rule:#C6D4C8;
--blue:#1E3D8C;--red:#B0241C;--green:#1B6845;--tint:#E1EADF;--redtint:#F7E4DF;
--c-relevance:#2F5DA8;--c-location:#2E8A57;--c-value:#A07D10;--c-eligibility:#7A4FA0;--c-deadline:#C2581C;--c-emd:#5C6B7A"""
_DARK = """--paper:#0D1C17;--sheet:#13271F;--ink:#E3EDE6;--muted:#A2B8AC;--rule:#2B443A;
--blue:#A9BDFF;--red:#FF9283;--green:#82D6A8;--tint:#183128;--redtint:#2C1714;
--c-relevance:#7FA2E8;--c-location:#5FC08A;--c-value:#D9B44A;--c-eligibility:#B48AD8;--c-deadline:#EE8A55;--c-emd:#8D9CAB"""

_CSS = (
    ":root{color-scheme:light dark;" + _LIGHT + """;
--ledger:#0F2A22;--ledger2:#163A2F;--l-ink:#EAF2EC;--l-mut:#A9C4B6;--l-rule:#2F5547;--l-red:#FF8070;--sage:#9FD2B8;
--slab:"Zilla Slab",Rockwell,"Roboto Slab","Bookman Old Style",Georgia,serif;
--sans:"Public Sans","Segoe UI",system-ui,-apple-system,"Helvetica Neue",Arial,sans-serif}
:root[data-theme=light]{color-scheme:light}
:root[data-theme=dark]{color-scheme:dark;""" + _DARK + """}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){""" + _DARK + """}}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--paper);color:var(--ink);font:16px/1.6 var(--sans)}
h1,h2,h3{font-family:var(--slab);font-weight:600;line-height:1.12;margin:0}
p{margin:0}
a{color:var(--blue);text-underline-offset:3px}
:focus-visible{outline:3px solid var(--blue);outline-offset:3px;border-radius:3px}
.mast :focus-visible{outline-color:var(--sage)}
.vh{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.wrap{max-width:820px;margin:0 auto;padding:0 24px}
.num,.score,.days,.left,.seal b{font-family:var(--slab);font-variant-numeric:tabular-nums lining-nums}

/* masthead: fixed ledger green in both themes */
.mast{position:relative;overflow:hidden;background:var(--ledger);background:radial-gradient(ellipse 70% 90% at 85% 10%,var(--ledger2),var(--ledger) 70%);color:var(--l-ink);padding:22px 0 26px}
.mast .rings{position:absolute;right:-90px;top:-110px;width:360px;height:360px;opacity:.55;pointer-events:none}
.mast .wrap{position:relative}
.brand{display:flex;align-items:center;gap:10px;font:700 21px var(--slab);color:var(--l-ink)}
.brand svg{flex:none}
h1{font-size:46px;letter-spacing:-.01em;line-height:1.04;margin:26px 0 6px}
.for{color:var(--l-mut);margin:0 0 14px}
.summary{font:600 22px/1.3 var(--slab);max-width:32em}
.strip{margin-top:24px;border-top:1px solid var(--l-rule);padding-top:14px}
.strip h2{font-size:19px}
.strip>p{font-size:14px;color:var(--l-mut);margin-top:2px}
.scrollx{overflow-x:auto;-webkit-overflow-scrolling:touch;margin-top:10px;padding-bottom:4px}
.track{position:relative;min-width:620px;padding:0 40px}
.track .area{position:relative}
.zone{position:absolute;top:0;bottom:30px;left:0;background:rgba(255,128,112,.12);border-bottom:3px solid var(--l-red);border-radius:4px 4px 0 0}
.zone b{position:absolute;left:8px;bottom:6px;font-size:13px;font-weight:600;color:var(--l-red);white-space:nowrap}
.marks{list-style:none;margin:0;padding:0}
.mk{position:absolute;transform:translateX(-50%);display:inline-flex;align-items:center;justify-content:center;min-height:40px;min-width:60px;padding:0 10px;border-radius:20px;background:var(--l-ink);color:var(--ledger);font-size:14px;font-weight:600;text-decoration:none;white-space:nowrap}
.mk:hover{background:#fff}
.mk.soon{background:var(--l-red);color:#2A0A06}
.axis{position:absolute;left:0;right:0;bottom:0;height:30px;border-top:1px solid var(--l-rule)}
.axis span{position:absolute;top:5px;transform:translateX(-50%);font-size:13px;color:var(--l-mut);white-space:nowrap}
.axis span.now{color:var(--l-ink);font-weight:600}
.strip .later{font-size:14px;color:var(--l-mut);margin-top:6px}

/* notes under the masthead */
.notes{display:grid;gap:8px;margin:24px 0 0}
.note{display:flex;gap:10px;align-items:flex-start;font-size:15px;line-height:1.45;padding:10px 12px;border-radius:6px;background:var(--tint)}
.note svg{flex:none;margin-top:2px}
.note.sample{color:var(--red);background:var(--redtint)}

/* sections */
h2.sec{font-size:30px;margin:40px 0 4px}
.hint{color:var(--muted);margin:0 0 14px;font-size:15px;max-width:42em}
.legend{display:flex;flex-wrap:wrap;gap:6px 18px;font-size:14px;color:var(--muted);margin:0 0 16px;padding:0;list-style:none}
.legend li::before{content:"";display:inline-block;width:11px;height:11px;border-radius:3px;margin-right:7px;background:var(--sw);vertical-align:-1px}

/* a match is a bid slip */
.tender{display:grid;grid-template-columns:78px minmax(0,1fr);gap:0 20px;background:var(--sheet);border:1px solid var(--rule);border-left:6px solid var(--blue);border-radius:8px;padding:20px 22px;margin:0 0 16px}
.tender.urgent{border-left-color:var(--red)}
.tender:target{box-shadow:0 0 0 3px var(--blue)}
.seal{width:78px;height:78px;border-radius:50%;border:2px solid currentColor;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;color:var(--blue)}
.seal b{font-size:28px;font-weight:700;line-height:1}
.seal small{font-size:12.5px;font-weight:600;margin-top:2px}
.title{font-size:20px;line-height:1.25;overflow-wrap:anywhere}
.org{color:var(--muted);font-size:15px;margin-top:4px;overflow-wrap:anywhere}
.when{display:flex;flex-wrap:wrap;gap:8px 22px;align-items:center;margin-top:14px;padding:10px 0;border-top:1px dashed var(--rule);border-bottom:1px dashed var(--rule)}
.when div{font-size:15px;line-height:1.35}
.when div span{display:block;font-size:13.5px;color:var(--muted)}
.when .left{font-size:28px;font-weight:700;line-height:1}
.when .left small{font:500 14px var(--sans);color:var(--muted)}
.tender.urgent .left{color:var(--red)}
.stamp{display:inline-block;border:3px double var(--red);color:var(--red);padding:2px 10px;border-radius:5px;transform:rotate(-4deg);font:700 15px var(--slab);letter-spacing:.02em}
.kv{display:flex;flex-wrap:wrap;gap:10px 28px;margin:14px 0 0}
.kv div{font-size:15px}
.kv dt{font-size:13.5px;color:var(--muted)}
.kv dd{margin:0;font-weight:500;overflow-wrap:anywhere}
.ref{white-space:nowrap}
.bar{display:flex;height:10px;margin:16px 0 0;background:var(--tint);border-radius:5px;overflow:hidden}
.bar i{display:block;height:100%}
details{margin-top:8px;font-size:15px}
summary{cursor:pointer;color:var(--blue);font-weight:600;min-height:44px;display:flex;align-items:center}
.why{width:100%;border-collapse:collapse;margin-top:2px}
.why td{padding:6px 10px 6px 0;border-top:1px solid var(--rule);vertical-align:top}
.why td.pts{white-space:nowrap;text-align:right;font-family:var(--slab);font-variant-numeric:tabular-nums}
.why td.name{white-space:nowrap}
.why td.name::before{content:"";display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:7px;background:var(--sw)}
.contact{color:var(--muted);margin-top:8px;overflow-wrap:anywhere}

/* near misses: one sheet, ruled rows */
.misses{list-style:none;margin:0;padding:0;background:var(--sheet);border:1px solid var(--rule);border-radius:8px;overflow:hidden}
.misses li{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:2px 18px;padding:14px 20px;border-top:1px solid var(--rule)}
.misses li:first-child{border-top:0}
.misses li.urgent{box-shadow:inset 6px 0 0 var(--red)}
.misses .title{font-size:17px;font-family:var(--sans);font-weight:600;line-height:1.35}
.misses .potential{font-family:var(--slab);font-weight:600;color:var(--muted);text-align:right;font-size:15px}
.misses .meta{grid-column:1/3;color:var(--muted);font-size:14px;overflow-wrap:anywhere}
.misses .reason{grid-column:1/3;margin-top:4px;font-size:15px}
.misses .reason b{color:var(--red)}
.empty{background:var(--sheet);border:1.5px dashed var(--rule);border-radius:8px;padding:20px;color:var(--muted)}
.empty code{color:var(--ink)}

footer{margin-top:48px;padding:28px 0 56px;border-top:2px solid var(--ink);color:var(--muted);font-size:14px}
footer .auth{color:var(--ink);font:600 19px/1.35 var(--slab);max-width:40em;margin-bottom:12px}
footer p+p{margin-top:8px}

@media (max-width:600px){
 .wrap{padding:0 16px}
 h1{font-size:34px;margin-top:20px}.summary{font-size:19px}
 h2.sec{font-size:26px}
 .tender{grid-template-columns:minmax(0,1fr);padding:18px 16px}
 .seal{width:auto;height:auto;border-radius:20px;flex-direction:row;gap:8px;align-items:baseline;padding:4px 12px;justify-self:start;margin-bottom:10px}
 .seal b{font-size:22px}
 .misses li{grid-template-columns:minmax(0,1fr);padding:14px 16px}
 .misses .potential{text-align:left}
 .misses .meta,.misses .reason{grid-column:1}
}
@media print{.mast{background:none;color:#000}.mk{border:1px solid #000}.tender,.misses{break-inside:avoid}}
@media (prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important}}
"""
)

_RINGS = (
    '<svg class="rings" viewBox="0 0 360 360" aria-hidden="true" focusable="false">'
    '<g fill="none" stroke="#2F5547" stroke-width="1.5"><circle cx="180" cy="180" r="170"/>'
    '<circle cx="180" cy="180" r="125" stroke-dasharray="4 6"/><circle cx="180" cy="180" r="80"/>'
    '<path d="M180 10V350M10 180H350"/></g>'
    '<path d="M180 180L180 10A170 170 0 0 1 327 95Z" fill="#9FD2B8" opacity=".16"/>'
    '<circle cx="262" cy="70" r="6" fill="#FF8070"/><circle cx="118" cy="132" r="5" fill="#EAF2EC"/>'
    '<circle cx="226" cy="246" r="5" fill="#EAF2EC"/></svg>'
)

_LOGO = (
    '<svg width="28" height="28" viewBox="0 0 30 30" aria-hidden="true" focusable="false">'
    '<circle cx="15" cy="15" r="13" fill="none" stroke="#9FD2B8" stroke-width="2"/>'
    '<circle cx="15" cy="15" r="7" fill="none" stroke="#9FD2B8" stroke-width="1.5" opacity=".6"/>'
    '<path d="M15 15 L15 2 A13 13 0 0 1 26.3 8.5 Z" fill="#9FD2B8" opacity=".45"/>'
    '<circle cx="21" cy="9" r="2.6" fill="#FF8070"/></svg>'
)

_ICON_INFO = (
    '<svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true" focusable="false">'
    '<circle cx="9" cy="9" r="8" fill="none" stroke="currentColor" stroke-width="2"/>'
    '<path d="M9 4.5v5.5M9 12.5v1" stroke="currentColor" stroke-width="2"/></svg>'
)
_ICON_DOC = (
    '<svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true" focusable="false">'
    '<path d="M4 1.5h7l4 4v11H4z" fill="none" stroke="currentColor" stroke-width="1.8"/>'
    '<path d="M7 9h5M7 12h5" stroke="currentColor" stroke-width="1.6"/></svg>'
)

AUTHORITATIVE = (
    "The official tender document on the issuing portal is always authoritative. "
    "Check eligibility, dates, values and required documents there before you bid."
)

_STRIP_DAYS = 30   # the masthead strip shows deadlines this many days ahead
_LANE_PX = 48      # vertical room per row of deadline tags
_MIN_GAP = 12.0    # tags closer than this (percent of the strip) go on separate rows


def _short(day: date) -> str:
    return f"{day.day} {day.strftime('%b')}"


def _strip_html(d: Digest) -> str:
    """Deadline strip: each new match as a tag at its closing date, next 30 days."""
    if not d.matches:
        return ""
    ordered = sorted(d.matches, key=lambda r: (r.days_left, r.tender.id))
    inside = [r for r in ordered if r.days_left <= _STRIP_DAYS]
    lanes: list[float] = []
    tags = []
    for r in inside:
        pos = 100 * r.days_left / _STRIP_DAYS
        for i, end in enumerate(lanes):
            if pos - end >= _MIN_GAP:
                lanes[i] = pos
                lane = i
                break
        else:
            lane = len(lanes)
            lanes.append(pos)
        t = r.tender
        tags.append(
            f'<li><a class="mk{" soon" if r.urgent else ""}" href="#{escape(t.id)}" '
            f'style="left:{pos:.2f}%;top:{lane * _LANE_PX}px">'
            f'<span class="vh">{escape(t.title)}, closes </span>{_short(t.deadline)}</a></li>'
        )
    height = max(1, len(lanes)) * _LANE_PX + 30 + 28   # tag rows, zone label, axis
    urgent_w = 100 * min(d.urgent_days, _STRIP_DAYS) / _STRIP_DAYS
    ticks = "".join(
        f'<span class="now" style="left:0%">Today</span>' if n == 0 else
        f'<span style="left:{100 * n / _STRIP_DAYS:.2f}%">{_short(d.date + timedelta(days=n))}</span>'
        for n in (0, 7, 14, 21, 28)
    )
    beyond = len(ordered) - len(inside)
    later = (
        f'<p class="later">{beyond} more match{"es" if beyond != 1 else ""} close{"s" if beyond == 1 else ""} '
        f"later than {_STRIP_DAYS} days.</p>" if beyond else ""
    )
    return f"""
  <section class="strip" aria-labelledby="sh">
    <h2 id="sh">Deadlines in the next {_STRIP_DAYS} days</h2>
    <p>Each tag is a new match at its closing date. Red tags close within {d.urgent_days} days. Select one to jump to it.</p>
    <div class="scrollx"><div class="track"><div class="area" style="height:{height}px">
      <div class="zone" style="width:{urgent_w:.2f}%"><b>Within {d.urgent_days} days</b></div>
      <ol class="marks" aria-label="New matches by closing date">{"".join(tags)}</ol>
      <div class="axis" aria-hidden="true">{ticks}</div>
    </div></div></div>{later}
  </section>"""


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
    flag = '<span class="stamp">Closes soon</span>' if r.urgent else ""
    days = "0" if r.days_left == 0 else str(r.days_left)
    day_word = "closes today" if r.days_left == 0 else ("day left" if r.days_left == 1 else "days left")
    return f"""
<article class="tender{' urgent' if r.urgent else ''}" id="{escape(t.id)}">
  <div class="seal" aria-hidden="true"><b>{r.score}</b><small>of 100</small></div>
  <div>
    <h3 class="title">{escape(t.title)}</h3>
    <p class="org">{escape(t.issuing_body)}</p>
    <p class="vh">Score {r.score} of 100.{' Closes within a week.' if r.urgent else ''}</p>
    <div class="when">
      <div class="left">{days} <small>{day_word}</small></div>
      <div><span>Bid closes</span>{t.deadline.strftime('%d %b %Y')}</div>
      {flag}
    </div>
    <dl class="kv">
      <div><dt>Location</dt><dd>{where}</dd></div>
      <div><dt>Estimated value</dt><dd>{escape(format_inr(t.estimated_value))}</dd></div>
      <div><dt>EMD</dt><dd>{escape(format_inr(t.emd))}</dd></div>
      <div><dt>Reference</dt><dd class="ref">{escape(t.id)}</dd></div>
    </dl>
    {_bar(r)}
    <details><summary>Why this score</summary>
      <table class="why">{rows}</table>
      <p class="contact">Contact {escape(t.contact_email)}, {escape(t.contact_phone)}</p>
    </details>
  </div>
</article>"""


def _miss_html(r: ScoreResult) -> str:
    t = r.tender
    label = "Not eligible" if r.hard_fails else "Below threshold"
    side = f"{r.score} now, {r.potential_score} if eligible" if r.hard_fails else f"{r.score} of 100"
    due = f"due {t.deadline.strftime('%d %b')}" + (", closes soon" if r.urgent else "")
    return f"""
<li class="{'urgent' if r.urgent else ''}">
  <h3 class="title">{escape(t.title)}</h3>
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
<meta name="color-scheme" content="light dark">
<title>tenderradar digest {d.date.isoformat()}</title>
<style>{_CSS}</style>
</head>
<body>
<header class="mast">
{_RINGS}
<div class="wrap">
  <p class="brand">{_LOGO}tenderradar</p>
  <h1>{d.date.strftime('%A')} {d.date.day} {d.date.strftime('%B %Y')}</h1>
  <p class="for">Tender digest for {escape(d.profile_name)}, {d.date.isoformat()}</p>
  <p class="summary">{escape(_summary(d))}</p>
  {_strip_html(d)}
</div>
</header>
<div class="wrap">
<div class="notes">
  <p class="note sample">{_ICON_INFO}<span>Built from the invented sample tender file. None of these tenders, issuers or contacts are real.</span></p>
  <p class="note">{_ICON_DOC}<span>{escape(AUTHORITATIVE)}</span></p>
</div>
<main>
<section aria-labelledby="m">
  <h2 class="sec" id="m">New matches</h2>
  <p class="hint">Scored {d.match_threshold} or more. A red edge and a Closes soon stamp mean it closes within {d.urgent_days} days.</p>
  <ul class="legend" aria-label="Score colours">{legend}</ul>
  {matches}
</section>
<section aria-labelledby="n">
  <h2 class="sec" id="n">Near misses</h2>
  <p class="hint">Relevant tenders that failed a rule or scored between {d.near_miss_floor} and {d.match_threshold - 1}.</p>
  {misses}
</section>
</main>
<footer>
  <p class="auth">{escape(AUTHORITATIVE)}</p>
  <p>{escape(_footer_counts(d))}</p>
  <p>Generated locally by tenderradar from sample data. This digest was written to a file and not emailed.</p>
</footer>
</div>
</body>
</html>
"""


# --- json (for the static web demo) -----------------------------------------------

def _result_dict(r: ScoreResult) -> dict:
    t = r.tender
    e = t.eligibility
    return {
        "id": t.id,
        "title": t.title,
        "issuing_body": t.issuing_body,
        "category": t.category,
        "location": t.location,
        "city": t.city,
        "description": t.description,
        "estimated_value": t.estimated_value,
        "estimated_value_text": format_inr(t.estimated_value),
        "emd": t.emd,
        "emd_text": format_inr(t.emd),
        "published": t.published.isoformat(),
        "deadline": t.deadline.isoformat(),
        "days_left": r.days_left,
        "urgent": r.urgent,
        "eligibility": {
            "min_turnover_text": format_inr(e.min_turnover) if e.min_turnover else "none",
            "min_years": e.min_years,
            "certifications": list(e.certifications),
        },
        "score": r.score,
        "potential_score": r.potential_score,
        "status": r.status.value,
        "hard_fails": list(r.hard_fails),
        "near_miss_reason": _near_miss_reason(r) if r.status is Status.NEAR_MISS else "",
        "matched_keywords": list(r.matched_keywords),
        "components": [
            {
                "name": n,
                "label": LABELS[n],
                "points": round(r.components[n].points, 1),
                "max": round(100 * r.components[n].weight / sum(c.weight for c in r.components.values()), 1),
                "fraction": round(r.components[n].fraction, 3),
                "reason": r.components[n].reason,
            }
            for n in COMPONENTS
        ],
    }


def digest_to_dict(d: Digest, profile: CompanyProfile) -> dict:
    """The digest as plain data for the static web demo (no contact details, no state)."""
    return {
        "date": d.date.isoformat(),
        "summary": _summary(d),
        "authoritative": AUTHORITATIVE,
        "sample_data": True,
        "match_threshold": d.match_threshold,
        "near_miss_floor": d.near_miss_floor,
        "urgent_days": d.urgent_days,
        "counts": {
            "considered": d.considered,
            "matches": len(d.matches),
            "near_misses": len(d.near_misses),
            "already_seen": d.already_seen_count,
            "expired": d.expired_count,
            "excluded": d.excluded_count,
            "low": d.low_count,
        },
        "profile": {
            "name": profile.name,
            "capabilities": list(profile.capabilities),
            "states_served": list(profile.states_served),
            "nearby_states": list(profile.nearby_states),
            "value_band_text": f"{format_inr(profile.min_contract_value)} to {format_inr(profile.max_contract_value)}",
            "turnover_text": format_inr(profile.turnover),
            "years_in_business": profile.years_in_business,
            "certifications": list(profile.certifications),
            "emd_budget_text": format_inr(profile.emd_budget),
        },
        "matches": [_result_dict(r) for r in d.matches],
        "near_misses": [_result_dict(r) for r in d.near_misses],
    }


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
