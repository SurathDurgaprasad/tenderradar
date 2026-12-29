# Hosting tenderradar for free

tenderradar is a free, open-source tool. Everything below runs on free tiers that need no
card: GitHub Pages for the web demo and GitHub Actions (or your own machine) for the daily
digest. Nothing here costs money, and nothing has been deployed yet.

## The web demo (GitHub Pages)

`site/` is a static page with no build step. It shows the scored sample digest and lets a
visitor ask Claude about any tender with their **own** Claude API key, straight from the
browser. No server takes part, so there is nothing else to host.

- `.github/workflows/pages.yml` runs the tests, regenerates `site/data/sample-digest.json`
  (`tenderradar export`) and the full HTML digest (`tenderradar digest`), and deploys `site/`
  on every push to `main` or by hand. The deploy job is skipped while the repository is
  private.
- To switch it on once the repository is public: **Settings > Pages > Build and deployment >
  Source: GitHub Actions**, then run the workflow. The page lives at
  `https://surathdurgaprasad.github.io/tenderradar/`.
- Asset paths are relative, so the page works under `/tenderradar/`, from any folder, or with
  `python3 -m http.server` inside `site/`.
- `site/config.js` (optional) sets the default model, the data file and the SDK URL. There is
  no `apiBase`: the browser calls the Claude API directly with the visitor's key, using
  `@anthropic-ai/sdk` 1.25.0 from esm.sh with `dangerouslyAllowBrowser: true`.

No Hugging Face Space is needed. The daily digest is a run-once batch job, not a web server.

## The daily digest

- `Dockerfile`: the daily job as an image (`tenderradar digest`, non-root, `state/` and `out/`
  as volumes). On any machine you already have, a cron line such as
  `0 7 * * * docker run --rm -v /srv/tr/state:/app/state -v /srv/tr/out:/app/out tenderradar`
  (the image runs as uid 10001, so `chown -R 10001 /srv/tr` first).
- `.github/workflows/daily-digest.yml`: the same job on GitHub Actions at 07:00 IST, off until
  the repository variable `TENDERRADAR_SCHEDULE_ENABLED` is `1`. GitHub Actions minutes are
  free for public repositories. The dedup store travels in the Actions cache; GitHub drops a
  cache unused for 7 days, after which open tenders are reported once more. Scheduled runs only
  start from the repository's default branch.
- `.github/workflows/ci.yml`: Python tests on Ubuntu and Windows, plus the web demo tests.

## Open work (good first contributions)

1. **A real tender source.** Only the local-file adapter exists (`sources/local_file.py`). Each
   real feed (for example a portal's published feed or API) needs its own `TenderSource`
   adapter and a terms-of-use review before anything is fetched. Scraping portals is
   deliberately not done.
2. **Sending the digest.** `emailer.py` is permanently disabled by design and the `.eml` is only
   written to a file. Sending would need a mail provider and an explicit decision to turn it on.
3. **Several profiles.** The CLI runs one company profile. A folder of profiles, each with its
   own dedup state, would let one run serve several companies.
4. **Lasting state.** The Actions cache is fine for one company; a longer-lived setup should keep
   the dedup store on a volume.
5. **Corrigenda.** Dedup is by tender id, so a re-issued tender under a new id shows as new.
