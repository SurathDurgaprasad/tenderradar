# tenderradar

tenderradar matches public tenders against a small contractor's profile and writes a daily
digest. Every score from 0 to 100 comes with a breakdown you can read.

The demo company is **Brightline Systems & Electricals Pvt Ltd (fictional)**, an IT and
electrical contractor in Telangana and Andhra Pradesh. **All tender data is invented sample
data.** The issuing bodies are fictional, emails use `example.com`, and phone numbers follow
`+91 90000 000XX`. Nothing scrapes real portals, and nothing sends email.

## What it does

- Loads a **company profile** (YAML) with capabilities, excluded keywords, served and nearby
  states, contract value band, turnover, years in business, certifications and EMD budget.
- Loads **tenders** through a source adapter interface. The only adapter is a local-file
  adapter (JSON or CSV).
- **Scores** each tender out of 100 using weights from `config/scoring.yaml`:

  | Component | Default weight | How it works |
  |---|---|---|
  | Relevance | 35 | 70% from capability keyword hits (3 hits earn full credit), 30% from TF-IDF cosine similarity against the batch |
  | Location | 15 | Served state 1.0, Pan-India 0.75, nearby state 0.5, otherwise 0 |
  | Value | 15 | Inside the band 1.0 (both ends count). Below the minimum: `value/min`. Above the maximum: `max/value`, or a hard fail if configured. Not disclosed: 0.5 |
  | Eligibility | 15 | Turnover, years and required certifications (case-insensitive). Any failure is a **hard fail** |
  | Deadline | 10 | Expired tenders are **excluded**. With fewer than `min_days_to_prepare` (7) days left the credit is `days/7`. A tender closing today gets 0 |
  | EMD | 10 | Within budget, or no EMD: 1.0. Over budget is a **hard fail** by default |

  - **Hard fails** set the score to 0. The reason is recorded, and so is the "potential" score
    the tender would have had. A relevant tender that hard-fails becomes a *near miss*.
  - **Relevance gate**: if relevance is below `min_relevance`, the score is capped just under
    the near-miss floor, with a reason. An off-topic tender never shows up.
  - **Excluded keywords** (for example "civil construction" or "catering") exclude a tender
    outright.
- **Daily digest** (`tenderradar digest --date YYYY-MM-DD`) writes four files:
  - HTML
  - Markdown
  - plain text
  - an `.eml` email body, generated to a file only and **never sent**

  The digest lists new matches (score of 70 or more) sorted by score, with deadlines inside 7
  days highlighted. Below them come the near misses, each with the reason it failed. Tenders
  already reported on an earlier date are deduplicated through a local SQLite store.
  Re-running the same date gives the same result.

## Setup (Python 3.11+)

Windows 11 (PowerShell):

```powershell
cd tenderradar
py -3.14 -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
```

Linux / macOS:

```bash
cd tenderradar
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
```

The only runtime dependency is PyYAML. pytest is for tests. TF-IDF is implemented in pure
Python, so scikit-learn is not needed.

## Usage

```powershell
# Daily digest (writes to .\out, dedup state in .\state\seen.sqlite3)
.venv\Scripts\tenderradar digest --date 2026-12-27

# Dry run: write the files but don't mark anything as seen
.venv\Scripts\tenderradar digest --date 2026-12-27 --no-record --out out\preview

# Explain one tender's score
.venv\Scripts\tenderradar score --date 2026-12-27 --id TR-2026-010

# Score everything published by a date
.venv\Scripts\tenderradar list --date 2026-12-27

# Use the CSV copy of the data instead of the JSON
.venv\Scripts\tenderradar digest --date 2026-12-27 --data data\tenders.csv
```

On Linux/macOS use `.venv/bin/tenderradar` and forward slashes, for example
`.venv/bin/tenderradar digest --date 2026-12-27 --data data/tenders.csv`. Without installing,
`PYTHONPATH=src python3 -m tenderradar ...` also works when PyYAML is present.

Every command accepts `--profile`, `--config`, `--data`, `--state` and `--date`. `digest` also
accepts `--out` and `--no-record`. `python -m tenderradar ...` works too.

Sample output is in [`examples/`](examples/):
- `digest-2026-12-27.*` is the first run.
- `day2-2026-12-28/` is the next day's run on the same state. It shows only the three tenders
  published that day, and 17 are reported as already seen.

To regenerate the sample data, run `.venv\Scripts\python tools\make_sample_data.py`
(Linux/macOS: `.venv/bin/python tools/make_sample_data.py`). It rewrites both the JSON and the CSV.

## Running it every day

| Path | What it does |
|---|---|
| `Dockerfile` | Runs `tenderradar digest` once and exits; mount `state/` (dedup store) and `out/` (digest files) as volumes |
| `.github/workflows/daily-digest.yml` | 07:00 IST every day: tests, then the digest as a run artifact. **Off** until the repository variable `TENDERRADAR_SCHEDULE_ENABLED` is `1`; can also be started by hand with a date |
| `.github/workflows/ci.yml` | Runs the tests on Ubuntu and Windows, Python 3.11 and 3.13 |

```bash
docker build -t tenderradar .
docker run --rm -v "$PWD/state:/app/state" -v "$PWD/out:/app/out" tenderradar digest --date 2026-12-27
```

The data is still the invented sample file, so a daily run today only shows how the pieces fit.
[HOSTING.md](HOSTING.md) lists what a sellable service still needs (a real tender source,
sending email, one profile per client, payments).

## Environment variables

Secrets come **only** from environment variables. There is no hard-coded secret, and `.env` is
git-ignored. See [`.env.example`](.env.example). tenderradar does not load `.env` by itself, so
set the variables in your shell if you need them.

| Variable | Used for |
|---|---|
| `TENDERRADAR_SMTP_HOST`, `_PORT`, `_USER`, `_PASSWORD` | Read by the **disabled** SMTP stub only. `send()` always raises `EmailDisabledError`, and `smtplib` is never imported |
| `TENDERRADAR_DIGEST_TO`, `TENDERRADAR_DIGEST_FROM` | Addresses written into the generated `.eml` file |
| `TENDERRADAR_PROFILE`, `_SCORING`, `_DATA`, `_STATE`, `_OUT` | Default path overrides |

## Architecture

```
config/profile.yaml   company profile          config/scoring.yaml  weights & thresholds
data/tenders.json|csv sample tenders (invented)

src/tenderradar/
  models.py           Tender, Eligibility, CompanyProfile, INR formatting (lakh/crore)
  profile.py          load + validate profile YAML
  config.py           ScoringConfig (defaults + YAML loader, validates weights)
  text.py             tokenizer, phrase matcher, TF-IDF cosine (no dependencies)
  scoring.py          score_tender / score_all -> ScoreResult(score, potential, status,
                      components{fraction, weight, points, reason}, reasons, hard_fails)
  sources/base.py     TenderSource (abstract adapter interface)
  sources/local_file.py  LocalFileSource (JSON / CSV)
  state.py            SeenStore: SQLite dedup (tender_id -> first_seen date)
  digest.py           build_digest + Markdown / text / HTML renderers + .eml writer
  emailer.py          SmtpSender stub, permanently disabled
  cli.py              argparse CLI: digest | score | list
tools/make_sample_data.py   regenerates the sample JSON + CSV
tests/                      pytest suite (network calls are blocked by an autouse fixture)
```

The flow is: source `fetch()`, then keep tenders published on or before the date, then
`score_all` (one TF-IDF model per batch), then classify each tender as match, near miss, low,
ineligible, expired or excluded, then dedupe against `SeenStore`, then render and write the
files. A new source, such as an authorised API feed, only needs to implement
`TenderSource.fetch()`.

Statuses: `match` (score at or above the threshold), `near_miss` (score between the floor and
the threshold, or a hard fail whose potential score is at or above the floor), `low`,
`ineligible`, `expired`, `excluded`.

The HTML digest is one column with no external assets and no JavaScript, so it also works as
the HTML part of the email. It follows the TenderRadar product look: a ledger-green masthead
with the date, the summary and a strip of deadlines for the next 30 days (each tag links to its
match, red tags close within a week), then bid slips on pale sage paper. Each match shows its
score in a seal, the days left and closing date, value, EMD, location and reference, and a
segmented bar coloured by component. "Why this score" expands to show each component's reason.
Tenders closing within 7 days get a red edge and a "Closes soon" stamp. Headings and numbers use
Zilla Slab when it is installed (falling back to Rockwell, Roboto Slab or Georgia) and the body
uses Public Sans or the system UI font. It follows the reader's light or dark setting, is
responsive, and every format repeats that the official tender document is authoritative.

See [TESTING.md](TESTING.md) for tests and [NATIVE_REVIEW.md](NATIVE_REVIEW.md) for regional
language strings (there are none).
