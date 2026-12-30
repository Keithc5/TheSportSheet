# Release 2 — shadow R2 publishing (disabled until configured)

The existing GitHub Pages site, Python pipeline, and Cloudflare scheduler remain unchanged as the production path. This release adds a private, versioned R2 shadow store and a separately deployable read-only data Worker. The browser does not consume it yet.

## Manual configuration
1. In Cloudflare, select Storage & databases > R2 object storage. Review the billing terms and enable R2 only if acceptable. Create a Standard bucket called `the-sport-sheet-data`. Keep public bucket access disabled.
2. In R2 > Overview > Manage API tokens, create an R2 token with Object Read & Write permissions restricted **only** to this bucket. Copy its Access Key ID, Secret Access Key and S3 endpoint securely.
3. In https://github.com/Keithc5/TheSportSheet/settings/secrets/actions create repository **secrets** `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, and `R2_ENDPOINT` with those three values. Never paste credentials into chat, repo files, or logs.
4. Only when the publisher PR is merged and configuration is verified: create an Actions repository **variable** `R2_SHADOW_PUBLISH` = `true`. The next normal refresh writes the shadow snapshot. Verify the step logs and bucket object listing (`current.json` and `snapshots/<generation>/...`). Disable by setting the variable to false; no production site impact.
5. For the later browser-integration phase, create a **separate** Worker called `the-sport-sheet-data`, deploy [data-worker.mjs](data-worker.mjs) and bind the private R2 bucket as `SPORT_DATA`. The Worker exposes only current.json and exact public snapshot paths, never credentials, writes, listing, unrelated keys or private data. No change to the existing scheduler Worker.
6. Once R2 has a complete snapshot, verify the Worker current.json and all four immutable objects via its workers.dev URL. Audit source version, score revision, hashes, CORS, and timestamps. Do not configure production site to use the Worker until validation is complete.

## Retention and monitoring
Use Standard storage. Keep the shadow trial bounded, monitor R2 usage and apply a lifecycle rule for the snapshots/ prefix after reviewing the trial (initial target 7 days). Do not expire current.json. A prolonged collector outage could expire its referenced generation; the eventual browser must fall back to the last verified local/GitHub data in that case. No unbounded historical archive. The current snapshot is not the authoritative collector state; GitHub maintains throttle and recovery state.

## Reliability checklist
- [x] Locally tested publisher with immutable generations, manifest-last commitment, version consistency, no-change skip and upload failure preservation
- [x] Locally tested read-only R2 proxy, CORS, cache and write restriction
- [ ] R2 enabled with private bucket and scoped credentials
- [ ] Shadow publisher verified on live collector
- [ ] Actual storage and read/write usage reviewed
- [ ] Private-bucket data Worker deployed and runtime checked
- [ ] Browser and PWA read shadow snapshot in opt-in mode; fallback and version consistency tested
- [ ] Compare live data propagation against Pages
- [ ] Production cutover and reduced GitHub data commits only after verified safe state migration
- [ ] README updated, rollback verified

## Local tests
`python -m unittest discover -s tests -p test_r2_publisher.py`
`node --test cloudflare/data-worker.test.mjs`

GitHub's existing single writer remains the only publisher. Shadow upload runs after the successful collector job, and an R2 failure is a non-blocking warning, not a reason to interrupt the original Pages delivery. No new collector or cron is created. The later speed-optimized release can publish the scores checkpoint immediately once shadow reliability is proven.
