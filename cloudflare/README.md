# Independent refresh scheduler — Release 1

Status: implementation prepared; account provisioning, real GitHub API calls, CPU-limit validation and 48-hour trial are pending.

## Dashboard deployment (manual)
1. Open Cloudflare Dashboard > Workers & Pages > Create application > Worker (Hello World), name it `the-sport-sheet-scheduler`, and deploy the starter. This does not touch any existing zone.
2. Open the Worker > Edit code. Replace starter code with the contents of [worker.mjs](worker.mjs), then deploy.
3. Worker > Settings > Variables and Secrets: add a **Secret** named `GITHUB_TOKEN`. Use a fine-grained GitHub token restricted to Keithc5/TheSportSheet with Actions read/write; never put the token in source, a plain text variable or a chat message. Add a plain text variable `ENABLE_DISPATCH` = `false`.
4. Worker > Settings > Triggers (or Triggers > Cron Triggers): add exactly one UTC cron `* * * * *`. No public endpoint can dispatch jobs.
5. Check Observability / Logs for `skip` or `dry-run` and confirm there are no auth, malformed-response or CPU errors. The GitHub workflow is not triggered yet.
6. Only after dry-run verification, set `ENABLE_DISPATCH` to `true`. Check actual run history at https://github.com/Keithc5/TheSportSheet/actions/workflows/darts-results.yml. The Worker dispatches the same existing workflow with `full=false`, no new collector.
7. Rollback: set ENABLE_DISPATCH to false, or delete the Worker cron. Keep GitHub refresh enabled until the alternative proves reliable. Existing GitHub concurrency lock remains the definitive single-writer guard; a race with a push/native schedule can still queue a run. Do not dispatch via the public HTTP endpoint.

Optional Wrangler deployment: from this directory run `npx wrangler deploy`, then `npx wrangler secret put GITHUB_TOKEN` locally. Never commit secrets; config defaults to dry-run. Dashboard manual deployments do not automatically sync subsequent repo changes.

## Reliability checklist
- [x] Audit existing scheduler and collector
- [x] Implement dry-run scheduler with due check and fail-closed queue inspection
- [x] Unit test queue states, dry-run, successful dispatch, errors, token absence
- [ ] Provision separate Cloudflare Worker on free plan and verify secret setup
- [ ] Confirm deployed dry-run cron activity, API permissions and free CPU behavior
- [ ] Enable dispatch after successful verification
- [ ] Configure independent heartbeat alerts and stale-run reporting
- [ ] Observe 48 hours including active sport; record actual scheduled start gaps, dispatch acceptance, run duration, errors, data and Pages publication latency
- [ ] Target 95% due active start gaps within 7 minutes; alert >15 minutes; monitor actual results vs upstream availability
- [ ] Revisit native schedule only after successful observation; no competing writer or artificial commits
- [ ] Release 2: R2 versioned snapshots, last-good fallback, publisher, browser/PWA migration
- [ ] Release 3: sport-specific latency, source limits, resilience, README and reduce ChatGPT dependency

Local verification: `node --test cloudflare/worker.test.mjs` (11 tests). This is not a production runtime guarantee. The one-minute cron only dispatches at most once per five minutes of observed collector starts, and cannot eliminate GitHub runner queuing or upstream delays. All current provider throttles remain unchanged. CPU and API limits must be validated in real deployed logs. No billing changes required for this first trial.


### R2 snapshot retention

The production bucket `the-sport-sheet-data` has an enabled lifecycle expiration of 7 days for `snapshots/` only, with `current.json` excluded. Keep Standard storage. The existing single writer refreshes identical generation bytes at 5 days to avoid expiry and restores an expired generation on recovery. `retainedAt` records this retention refresh separately from `publishedAt`; it does not assert new sport data. This does not change the collector's fixture or results windows. If the collector is unavailable for over seven days, Pages remains the fallback until R2 publication resumes. Monitor R2 storage and operations as volume grows; the lifecycle is not a hard billing cap.
