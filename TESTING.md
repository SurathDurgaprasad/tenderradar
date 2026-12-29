# Testing tenderradar

## How to run

```powershell
cd tenderradar
.venv\Scripts\python -m pytest          # whole suite
.venv\Scripts\python -m pytest -v       # one line per test
.venv\Scripts\python -m pytest tests\test_scoring.py -k deadline
```

Linux / macOS:

```bash
cd tenderradar
.venv/bin/python -m pytest
# or, without installing (PyYAML and pytest present):
PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider
```

Web demo (Node 22 or newer, no packages):

```bash
node --test tests/web/*.test.mjs
```

The tests are deterministic. Every scoring test pins "today" to 2026-12-27, and state uses
`tmp_path`. An autouse fixture in `tests/conftest.py` replaces `socket.socket` and
`socket.create_connection` with a function that fails the test, so **no test can make a
network call**. Nothing sends email: the SMTP stub always raises.

## Latest run (2026-12-29, open-source branch)

Platform: Linux, Python 3.13, pytest 9.1.1, Node 22.24 (all preinstalled, nothing installed).

- `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider`: **94 passed**. New since the run
  below: `test_export.py` (4: the JSON export never records state, leaves out contact details,
  is the same after a recorded digest, and the committed `site/data/sample-digest.json` matches
  the CLI) and 3 in `test_hosting.py` (the Pages workflow, the CI web job, and that
  `site/digest/` matches `examples/`).
- `node --test tests/web/*.test.mjs`: **16 passed**. `keystore.test.mjs` (6: session storage by
  default, local storage only with Remember, Remove clears both, blocked storage, key checks,
  model list), `explain.test.mjs` (5: the key goes only into the SDK client and never into the
  request body, the request carries the score reasons, template notes, error messages never
  echo the key, empty answers), `site.test.mjs` (4: every local file the page references
  exists and is relative, the key field is a never-prefilled password input with the privacy
  note, no logging or key in URLs, no payment UI), and `app.test.mjs` (1: the page script with
  a small fake DOM and a fake SDK renders the digest, shows a template note, rejects a bad key,
  stores a good one in session storage, sends a Claude request with it and removes it).
- `node --check` on `site/config.js` and `site/js/*.js`: no errors.

Not run here: the page in a real browser (no browser on this machine; the layout has not been
looked at yet), a real Claude API call, `docker build`, and the GitHub workflows.

## Run after the digest redesign (2026-12-29)

Platform: Linux, Python 3.13, pytest 9.1.1 (preinstalled). Command:
`PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider`

```
87 passed
```

**87 passed, 0 failed, 0 skipped.** Before the redesign the same command gave 85 passed. The
two new tests in `test_digest.py` check that the HTML, Markdown and text digests all say the
official tender document is authoritative, and that the HTML deadline strip links every match
closing within 30 days (urgent ones in red). `test_hosting.py` (3) still checks the
Dockerfile's default command, the daily workflow's digest command and its state cache paths,
and the CI workflow's commands, and that the daily workflow is off unless
`TENDERRADAR_SCHEDULE_ENABLED` is `1`. `digest.py` also compiles under Python 3.11.

The sample digests were regenerated on Linux (`digest --date 2026-12-27`, then `--date
2026-12-28` on the same state), and a second regeneration is byte-identical for the HTML,
Markdown and text files. The redesigned HTML has not been viewed in a browser or an email
client yet. Not run here: `docker build` and the workflows (no Docker, workflows run on GitHub).

## Run before the redesign (2026-12-29)

`PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider` gave **85 passed**, and the
regenerated sample digests were byte-identical to `examples/`.

## Earlier run (2026-12-27)

Platform: Windows 11, Python 3.14.4, pytest 9.2.0

```
collected 82 items
...
============================= 82 passed in 0.60s ==============================
```

**82 passed, 0 failed, 0 skipped, 0 errors.**

| File | Tests | Covers |
|---|---:|---|
| `test_scoring.py` | 35 | Scoring edge cases (see below) |
| `test_sources.py` | 9 | Adapter interface, JSON/CSV parity, sample data invariants, error handling |
| `test_digest.py` | 9 | Digest selection, near-miss reasons, dedup across days, idempotent re-run, dry run, HTML escaping, urgent highlighting, empty digest, unsent `.eml` |
| `test_cli.py` | 7 | `digest` / `score` / `list`, bad date (exit 2), unknown id (exit 1), `--no-record` |
| `test_profile_and_config.py` | 7 | Profile validation, scoring config validation and overrides |
| `test_state.py` | 6 | SQLite dedup: new or seen, same-day idempotency, earliest date kept, persistence, backfill |
| `test_text.py` | 6 | Tokenizer, phrase boundaries, TF-IDF cosine |
| `test_emailer.py` | 3 | Stub disabled even when configured, `send()` raises, password not in `repr` |

### Scoring edge cases covered

- **Deadlines**
  - An expired tender (yesterday) is excluded with score 0 and an "Expired" reason.
  - A tender closing **today** is not expired but gets 0 deadline points.
  - Exactly N (7) days left gets full points.
  - N−1 days gets a proportional penalty, with "penalised" in the reason.
  - The urgent flag is set when 7 or fewer days are left.
- **Eligibility hard fails**
  - Turnover below the minimum: score 0, potential score kept, becomes a near miss when relevant.
  - Turnover **equal** to the minimum passes, and years **equal** to the minimum pass.
  - Years below the minimum fails.
  - A missing certification fails and is named in the reason. Certification matching is
    case-insensitive.
  - Three simultaneous failures are all reported.
- **EMD**
  - Over budget: hard fail.
  - **Equal** to budget: affordable.
  - Soft mode is available through config.
  - EMD of `None` or 0 gets full points.
- **Value**
  - **Both band boundaries** get full points.
  - Half the minimum gets 0.5.
  - 4× the maximum gets 0.25 (soft).
  - Above the maximum is a hard fail when configured.
  - An undisclosed value is neutral (0.5).
- **Location**: served state 1.0 (case-insensitive), nearby 0.5, Pan-India 0.75, unserved 0
  with the state named in the reason.
- **Other**
  - Excluded keyword: status excluded.
  - Weights come from config (proved with single-component weightings).
  - Component points sum to the score.
  - Score is an integer from 0 to 100.
  - An off-topic tender is clamped below the near-miss floor.
  - `score_all` sorts by score, with ties broken by id.
- **Dedup across days**: a tender reported on day 1 is not reported on day 2. A tender first
  published on day 2 appears only on day 2. Re-running the same day gives the same digest.

## TDD notes

Tests were written first and run red (`ModuleNotFoundError`) before each implementation batch.
Three test corrections were made during the green phase. Each was a wrong assumption in the
test, not a change to make code pass:

1. The "irrelevant tender" fixture inherited the category "IT & Electrical", which legitimately
   matches "electrical wiring". The fixture category was changed to "Textiles".
2. An "expired" fixture with deadline equal to day 1 is correctly live (closing today) on day 1.
   It was moved to the day before.
3. The urgent-class assertion depended on CSS class order. It now uses a regex on the element.

## Manual checks done (2026-12-27)

- `tenderradar digest --date 2026-12-27` on the sample data gave 8 new matches, 9 near misses,
  3 expired and 2 excluded. Output is in `examples/`.
- `tenderradar digest --date 2026-12-28` on the **same state** gave 3 new matches and
  17 already seen. This is the dedup demo, in `examples/day2-2026-12-28/`.
- The `--data data/tenders.csv` digest is byte-identical to the JSON digest, apart from the
  footer line.
- `tenderradar score --id TR-2026-010` shows the full breakdown and the hard-fail note
  (missing ISO 27001, potential score 82).
- A bad `--date 2026/12/27` exits with code 2 and a clear message.
- `python -m tenderradar` works.
- The HTML digest was screenshotted with headless Edge at 900px and 520px wide and reviewed
  visually. One layout fix came out of the review: ids broke mid-word at narrow widths, so ref
  ids are now `nowrap`, with `min-width:0` on grid cells. Headless Edge enforces a minimum
  window width of about 500px, so true 360px phone widths were not screenshotted.
- grep checks: no `smtplib`, `socket`, `urllib` or `requests` usage in `src/` (`smtplib` appears
  only in a docstring), and no hard-coded passwords.
- The `.eml` carries `X-Tenderradar-Not-Sent: true`, and no send path exists.
- No background processes were left running.

## Known gaps

- Relevance is keyword plus TF-IDF over the current batch. There are no synonyms or semantic
  embeddings, so "CCTV" does not match "video surveillance" unless both are listed. Stemming
  is limited to stripping plural "s".
- There are no rendering tests for real email clients. `<details>` (the "Why this score"
  expander) does not work in many email clients, so the plain-text part carries the full
  breakdown.
- Location is matched at state level only. City and district distance is not considered.
- Dedup is by tender id only. A tender re-issued under a new id (a corrigendum) shows up as new.
- The MIME boundary in the `.eml` is random, so the example `.eml` differs byte-for-byte
  between runs. The content is the same.
- There is no coverage measurement tool installed (pytest-cov was not added to keep
  dependencies minimal).
- Only a local-file source exists. Any real feed would need its own adapter and terms-of-use
  review.

## Run on Linux with packages installed (2026-12-29)

Node 24.24, Python 3.13, on a cloud machine with each project's listed packages installed.

`PYTHONPATH=src python3 -m pytest -q`: 85 passed.
