# Contributing to tenderradar

Thanks for helping. Small, focused pull requests are easiest to review.

1. Fork the repository and create a branch.
2. Set up: `python3 -m venv .venv && .venv/bin/python -m pip install -e ".[dev]"`
   (Windows: `py -m venv .venv` and `.venv\Scripts\python -m pip install -e ".[dev]"`).
3. Run the tests before and after your change:
   - Python: `.venv/bin/python -m pytest -q`
   - Web demo: `node --test tests/web/*.test.mjs` (Node 22 or newer, no packages needed)
4. If you change scoring, the digest or the sample data, regenerate the committed outputs:
   - `tenderradar digest --date 2026-12-27 --state /tmp/tr.db --out examples`, then
     `tenderradar digest --date 2026-12-28 --state /tmp/tr.db --out examples/day2-2026-12-28`
     (start with no `/tmp/tr.db`)
   - copy `examples/digest-2026-12-27.html` to `site/digest/`
   - `tenderradar export --date 2026-12-27` (writes `site/data/sample-digest.json`)
5. Open a pull request that says what changed and why.

Ground rules:

- Keep all data invented. Use `example.com` emails and `+91 90000 000XX` phone numbers.
- Do not add scrapers. A new tender source is a `TenderSource` adapter for a feed whose terms
  allow it.
- Never commit API keys or `.env` files. The web demo keeps a visitor's Claude key in their
  own browser only.
- Strings in Telugu, Hindi, Tamil or any other regional language go in
  [NATIVE_REVIEW.md](NATIVE_REVIEW.md) with the status "needs native-speaker review".

Good first issues are listed under "Open work" in [HOSTING.md](HOSTING.md).
