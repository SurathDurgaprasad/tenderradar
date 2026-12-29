# tenderradar: hosting and what a sellable service still needs

There is no cloud build of tenderradar (no `main` branch); this is the laptop build with small
hosting pieces added on Dec 29, 2026. Nothing has been deployed and no account exists.

## Built

- `Dockerfile`: the daily job as an image (`tenderradar digest`, non-root, `state/` and `out/`
  as volumes). On a small VM: a cron line such as
  `0 7 * * * docker run --rm -v /srv/tr/state:/app/state -v /srv/tr/out:/app/out tenderradar`
  (the image runs as uid 10001, so `chown -R 10001 /srv/tr` first).
- `.github/workflows/daily-digest.yml`: the same job on GitHub Actions at 07:00 IST, off until
  the repository variable `TENDERRADAR_SCHEDULE_ENABLED` is `1`. The dedup store travels in
  the Actions cache; GitHub drops a cache unused for 7 days, after which open tenders are
  reported once more. Scheduled runs only start from the repository's default branch.
- `.github/workflows/ci.yml`: tests on every push and pull request.

## Not built (decisions and accounts for Surath)

1. **A real tender source.** Only the local-file adapter exists (`sources/local_file.py`). Each
   real feed (for example a government eProcurement portal or an aggregator's API) needs its own
   `TenderSource` adapter and a terms-of-use review before anything is fetched. Scraping portals
   is deliberately not done.
2. **Sending the digest.** `emailer.py` is permanently disabled by design and the `.eml` is only
   written. Sending needs a mail provider account (SMTP or an HTTP API such as Resend), a
   verified domain, and a decision to turn sending on.
3. **One profile per client.** The CLI runs one company profile. A hosted service would run a
   folder of profiles (each with its own dedup state), like competitorspy's `run-all`.
4. **Lasting state for a hosted job.** The Actions cache is fine for one company; a paying
   service should keep the dedup store in a database or on a volume.
5. **Landing page, pricing and payments.** Neither build has them yet.
6. **Corrigenda.** Dedup is by tender id, so a re-issued tender under a new id shows as new.
