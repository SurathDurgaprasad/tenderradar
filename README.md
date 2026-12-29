# tenderradar

**See which public tenders are worth bidding on, and exactly why.** tenderradar scores each
tender from 0 to 100 against a small contractor's profile, explains every point, and writes a
daily digest.

Free and open source (MIT). No account, no sign-up, nothing to pay.

<!-- Add a screenshot here: docs/screenshot.png (the web demo or the HTML digest). -->

**Live demo:** coming soon (link placeholder: `https://surathdurgaprasad.github.io/tenderradar/`
once GitHub Pages is switched on).

> **All tender data is invented sample data.** The demo company is **Brightline Systems &
> Electricals Pvt Ltd (fictional)**, an IT and electrical contractor in Telangana and Andhra
> Pradesh. The issuing bodies are fictional, emails use `example.com`, and phone numbers follow
> `+91 90000 000XX`. Nothing scrapes real portals, and nothing sends email.

## Features

- **Explainable scores.** Six components (relevance, location, value, eligibility, deadline,
  EMD), each with a reason you can read. Hard fails show the score the tender would have had.
- **A daily digest** in four files: HTML, Markdown, plain text and an `.eml` email body that is
  written to a file and **never sent**. New matches first, deadlines inside 7 days highlighted,
  then near misses with the reason they failed.
- **No repeats.** A local SQLite file remembers which tenders were already reported.
- **A web demo** (`site/`) that runs as a static page: browse the sample digest and get a
  plain-language **bid note** for any tender.
- **Bring your own Claude key (optional).** With your key, Claude writes the bid note. Without
  one, the page stays in template mode and builds the note from the score.
- **Pure Python, one dependency** (PyYAML). TF-IDF is implemented in plain Python.

## How it scores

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

## Bring your own Claude key

The web demo's bid notes can be written by Claude, using **your** Anthropic API key.

- Open the demo, select **Template mode** (top right) or **Add your Claude key**, paste your
  key and select **Save key**. Get a key at https://platform.claude.com/settings/keys.
- **Where the key lives:** only in your browser. By default it is kept in `sessionStorage` and
  forgotten when you close the tab. Tick **Remember on this device** to keep it in
  `localStorage`. **Remove key** forgets it in both places.
- **Where the key goes:** only to the Claude API (`api.anthropic.com`), with your own request,
  through the official SDK (`@anthropic-ai/sdk` 1.25.0 loaded from esm.sh with
  `dangerouslyAllowBrowser: true`). tenderradar has no server, so the key is never stored on
  ours. It is never logged and never put in a URL.
- **What is sent:** the tender, its score breakdown and the company profile, nothing else.
- **Cost:** usage is billed to your own Anthropic account. The default model is
  `claude-opus-5-6`; you can pick Claude Sonnet 5.6 or Claude Haiku 5.5 in the key settings.
- **No key?** Everything still works. Bid notes are built from the score and labelled
  "Template mode: add your Claude key for AI-written results".

Anyone who can run code in your browser on that page could read a stored key, as with any
browser-held secret. Use a key you can revoke, and remove it when you are done.

## Run locally

Python 3.11 or newer.

Linux / macOS:

```bash
git clone https://github.com/SurathDurgaprasad/tenderradar
cd tenderradar
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"

.venv/bin/tenderradar digest --date 2026-12-27          # writes out/, dedup state in state/
.venv/bin/tenderradar digest --date 2026-12-27 --no-record --out out/preview   # dry run
.venv/bin/tenderradar score --date 2026-12-27 --id TR-2026-010   # explain one tender
.venv/bin/tenderradar list --date 2026-12-27            # score everything published by a date
.venv/bin/tenderradar export --date 2026-12-27          # JSON for the web demo
```

Windows 11 (PowerShell):

```powershell
cd tenderradar
py -3.14 -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\tenderradar digest --date 2026-12-27
.venv\Scripts\tenderradar digest --date 2026-12-27 --data data\tenders.csv   # CSV copy of the data
```

Without installing, `PYTHONPATH=src python3 -m tenderradar ...` also works when PyYAML is
present. Every command accepts `--profile`, `--config`, `--data`, `--state` and `--date`.
`digest` also accepts `--out` and `--no-record`; `export` accepts `--out`.

To score tenders for your own company, edit `config/profile.yaml` (and weights in
`config/scoring.yaml`).

The web demo needs no build. Serve the folder and open it:

```bash
cd site && python3 -m http.server 8000     # then open http://localhost:8000
```

Sample output is in [`examples/`](examples/): `digest-2026-12-27.*` is the first run and
`day2-2026-12-28/` is the next day's run on the same state (three new tenders, 17 already seen).
To regenerate the sample data, run `.venv/bin/python tools/make_sample_data.py`.

## Run the tests

```bash
.venv/bin/python -m pytest -q          # Python suite
node --test tests/web/*.test.mjs       # web demo (Node 22+, no packages needed)
```

An autouse fixture blocks every network call in the Python tests. See [TESTING.md](TESTING.md).

## Deploy for free

- **Web demo on GitHub Pages.** `.github/workflows/pages.yml` regenerates the page data with the
  CLI and deploys `site/` on every push to `main`. Turn it on once under **Settings > Pages >
  Source: GitHub Actions** (it is skipped while the repository is private). No backend is
  needed; `site/config.js` sets the default model and data file.
- **Daily digest on GitHub Actions.** `.github/workflows/daily-digest.yml` runs at 07:00 IST
  once the repository variable `TENDERRADAR_SCHEDULE_ENABLED` is `1`, and keeps the digest as a
  run artifact.
- **Daily digest anywhere else.** The `Dockerfile` runs `tenderradar digest` once and exits:

  ```bash
  docker build -t tenderradar .
  docker run --rm -v "$PWD/state:/app/state" -v "$PWD/out:/app/out" tenderradar digest --date 2026-12-27
  ```

Details in [HOSTING.md](HOSTING.md).

## Environment variables

Secrets come **only** from environment variables; `.env` is git-ignored and not loaded
automatically. See [`.env.example`](.env.example).

| Variable | Used for |
|---|---|
| `TENDERRADAR_SMTP_HOST`, `_PORT`, `_USER`, `_PASSWORD` | Read by the **disabled** SMTP stub only. `send()` always raises `EmailDisabledError`, and `smtplib` is never imported |
| `TENDERRADAR_DIGEST_TO`, `TENDERRADAR_DIGEST_FROM` | Addresses written into the generated `.eml` file |
| `TENDERRADAR_PROFILE`, `_SCORING`, `_DATA`, `_STATE`, `_OUT` | Default path overrides |

The Python CLI makes no AI calls and reads no Anthropic key.

## Project structure

```
config/profile.yaml   company profile          config/scoring.yaml  weights & thresholds
data/tenders.json|csv sample tenders (invented)

src/tenderradar/
  models.py           Tender, Eligibility, CompanyProfile, rupee formatting (lakh/crore)
  profile.py          load + validate profile YAML
  config.py           ScoringConfig (defaults + YAML loader, validates weights)
  text.py             tokenizer, phrase matcher, TF-IDF cosine (no dependencies)
  scoring.py          score_tender / score_all -> ScoreResult with a reason per component
  sources/            TenderSource interface + LocalFileSource (JSON / CSV)
  state.py            SeenStore: SQLite dedup (tender_id -> first_seen date)
  digest.py           build_digest, Markdown / text / HTML / JSON renderers, .eml writer
  emailer.py          SmtpSender stub, permanently disabled
  cli.py              argparse CLI: digest | score | list | export

site/                 static web demo (GitHub Pages)
  index.html, styles.css, config.js
  js/app.js           renders the digest, bid notes
  js/explain.js       Claude request, template notes, error messages
  js/keystore.js      where the visitor's key is kept (session or local storage)
  data/sample-digest.json, digest/   generated by the CLI
tests/                pytest suite;  tests/web/  node --test suite for the site
tools/make_sample_data.py   regenerates the sample JSON + CSV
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

## Contributing

Contributions are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) and the open work in
[HOSTING.md](HOSTING.md). Regional-language strings are tracked in
[NATIVE_REVIEW.md](NATIVE_REVIEW.md) (there are none yet); any you add need a native-speaker
review.

The official tender document on the issuing portal is always authoritative. tenderradar is a
reading aid, not bidding advice.

## Licence

[MIT](LICENSE). Copyright (c) 2026 Surath Durgaprasad.
