# The Sport Sheet

A personalised current-weekend and next-week (Monday–Sunday) sports fixture guide for Ireland, designed for GitHub Pages.

## Features
- Current Friday–Sunday and next Monday–Sunday views, with individual day and combined views
- Competition filters saved in the browser (horse racing off by default)
- Times in Europe/Dublin, including daylight-saving changes
- Scheduled GitHub Actions fixture refresh four times daily
- No fabricated fixtures or broadcaster listings

## Publish
1. Go to **Settings → Pages** in this repository.
2. Select **Deploy from a branch**, **main**, **/(root)** and save.
3. Go to **Actions → Refresh weekend fixtures → Run workflow** to populate the initial schedule.
4. If the workflow cannot push, enable **Read and write permissions** in **Settings → Actions → General → Workflow permissions**.
5. Visit https://keithc5.github.io/TheSportSheet/ once Pages has deployed.

## Coverage and limitations
The scraper uses unofficial ESPN endpoints for PGA Tour, DP World Tour, LPGA, Premier League, Champions League, World Cup, NFL, Six Nations and F1. These endpoints are not guaranteed to return all events and can change. The site deliberately does not substitute lower-tier events. GAA, darts, snooker and additional rugby feeds still require reliable providers. Golf tournaments may appear once rather than per daily round. TV broadcaster information for Ireland is not yet integrated and is left blank rather than guessed.

## Development
Run `python fetch.py` and `python -m http.server 8000` locally, then open http://localhost:8000.

## Data source strategy (November 2026)

- **ESPN public scoreboards:** automated fixture collection for selected football, NFL, golf and F1 feeds; endpoint availability and coverage vary.
- **Irish television guides:** a date-specific, source-attributed verified schedule is stored in `data/verified-tv-2026-11-13.json`. Sources: [The42](https://www.the42.ie/tv-guide-weekend-sport-180-7221059-Nov2026/) and [Irish Times](https://www.irishtimes.com/sport/2026/11/08/three-sporting-events-to-watch-this-week-your-handy-guide-to-sport-on-television/). It covers only November 13–15, 2026 and is **not** an automatically renewing TV feed.
- **Additional candidates for future licensed or permission-based integration:** TVGuide.ie sport listings and Onthebox Ireland sports schedules. Check site terms, robots rules, permitted extraction and data rights before building automated importers.
- **Quality:** A TV coverage start is not necessarily an event start; event entries tagged `TV coverage start · Ireland` should be interpreted accordingly. Some NFL fixture feed entries and TV coverage entries may represent the same game and appear separately.
- **Current gap:** reliable recurring Irish broadcaster mapping, additional rugby leagues, GAA, darts, snooker and golf per-round sessions. The fixture snapshot is populated, but the 75% threshold is not yet demonstrated for future weekends.

## Persistent source catalogue

See [sources/sources.json](sources/sources.json) for the structured inventory of APIs and sports information sites, including testing status and limitations. See [sources/README.md](sources/README.md) for the process to grow, validate and maintain the catalogue. Keep candidate sources distinct from tested automated feeds.

## Fixture reliability policy (November 2026)

- A tournament or meeting start is **not** an individual race/session start. In particular, ESPN F1 scoreboard event dates are discarded, not shown as race starts.
- F1 sessions are collected from `data/official-f1-sessions.json` with separate practice, qualifying, sprint and race records, each with an official Formula 1 URL and timezone-aware ISO timestamp. The 2026 Las Vegas GP race is **Sunday 22 November at 04:00 Ireland time** (Saturday 21 November 20:00 in Las Vegas).
- The source-health report exposes the number of official F1 sessions, malformed official schedule records, and ESPN single-source times. Other sports still use provisional ESPN timestamps and are **not yet independently corroborated**.
- Any newly scheduled F1 weekend needs a new official timetable entry; never promote the weekend opening date to a race start. Future improvements: automated official timetable ingestion, independent competition schedules for football/rugby/GAA, matching across providers, time-difference thresholds, missing-event alerts and a review queue.
- Collector unit tests explicitly prevent regression of the Las Vegas Friday/Sunday error.

### Formula 1 display policy
Only **Qualifying, Sprint Qualifying, Sprint and Race** sessions are displayed; free practice is excluded from both the collector and the page. [F1Calendar.com](https://f1calendar.com/) is a useful independent human-readable cross-check of race weekends and local times, alongside official Formula 1 session schedules. Its public webpage is not yet an automated feed in this project; do not label sessions as cross-referenced merely because the website is listed here.

## Fixture and TV search expansion (20 November 2026)

- Scheduled collection runs **six times a day** (03:17, 07:17, 11:17, 15:17, 19:17 and 23:17 UTC), and also on collector, fixture or source catalogue changes.
- ESPN discovery now attempts further European football leagues and rugby competitions. **An attempted endpoint is not proof of coverage**: the audit records failures and zero-event responses.
- Date-specific verified fixtures in `data/verified-fixtures.json` are merged into the feed with source URLs, timezone-aware kickoff and Irish broadcaster. The current verified supplement covers 21 November 2026; it does **not** automatically discover future weekends.
- `data/source-health.json` records per-provider requests, curated inventory loss, missing TV channels and rugby counts by date. It also records 30 calendar days of per-source availability; ten consecutive fully failed Irish-local days flag a retirement candidate for review. Multiple refreshes on one day count as one day; a partial/empty successful response is distinct from a failed source and does not prove complete coverage. Transient fixture requests already retry up to three attempts with exponential backoff; permanent 400/401/403/404/410 responses are not retried. A failing source is not automatically removed before reviewing its coverage and alternatives. Validation rejects malformed or duplicate fixture IDs and refuses to publish if verified matches or TV channels disappear.
- The site displays an explicit **TV not confirmed** label for unknown broadcasts. This is not a claim the match is unavailable on television. Only confirmed Irish broadcaster information is displayed.
- Automated tests cover curated fixtures, Irish TV fields, duplicate IDs and missing channel detection.

### Remaining production gaps

The additional ESPN league identifiers must be verified individually. Recurring broadcaster discovery and independent competition-level expected-match inventories are not yet implemented. A production-grade second-pass search should ingest permitted official competition fixture APIs, match against a separate fixture index, ingest Irish TV schedules from an authorized provider, reconcile aliases and kickoff changes, and alert on low coverage. Do not claim comprehensive fixtures or TV listings until those integrations are proven.


### NFL TV listings
Sky Sports NFL and Sky Sports+ assignments are matched by both teams and Irish fixture date, using the weekly [Sky Sports NFL guide](https://www.skysports.com/nfl/news/13582747/nfl-2026-season-live-on-sky-sports-fixtures-kick-off-times-tv-channel-for-games-this-week-and-weekend). Dated, independently checked listings are stored in `data/nfl-tv-verified.json`. `fetch.py` refreshes weekly Sky assignments on each scheduled run, preserves broadcaster provenance, and leaves games without verified Sky assignments unconfirmed rather than guessing. Sky Sports+ is not the same as Sky Sports NFL.\n
## Festive coverage audit (22 December 2026)

- `data/expected-fixtures.json` contains dated, independently enumerated fixture groups for URC, Premiership Rugby, Top 14, PDC sessions, senior GAA club football, Premier League and NFL Week 16. The collector reports matched versus expected, exact kickoff agreement, missing and ambiguous entries. Coverage outside these windows is still unknown; this inventory is **not** an automatically refreshed source.
- Dated corrections are merged from `data/verified-fixtures.json`, with official or cross-checked timestamps and Irish broadcaster provenance. Individual darts matches are listed when PDC publishes the order of play. Match timestamps from independent schedule providers are marked estimated, not verified start times; session starts remain available when individual pairings or order are unconfirmed.
- Irish Premier League TV matches require both clubs, date and kickoff when available. The Sky UK watch guide can independently support kickoff, but cannot alone confirm Irish broadcast rights. Conflicting December 30 listings are queued in the audit instead of guessed.
- All 16 NFL Week 17 finalized kickoffs have a dated official inventory; all 16 Week 18 midnight-US placeholders are shown as date/time TBC until the provider publishes a real kickoff. Incremental refreshes cannot restore a known placeholder or overwrite an already scheduled time with it. Dated league-confirmed kickoff disagreements are separately reported from unresolved secondary-guide disputes. The official pending-kickoff reference does not remove a fixture. Source health distinguishes timestamped from verified starts and field-specific cross-references.
- Read-only PR validation runs offline unit tests and JSON syntax checks. The main refresh workflow still owns publishing the generated snapshot.

Remaining work: live permissioned rugby adapters are not yet validated. The current source supplement only covers the documented festive window; continue daily discovery and independent inventory maintenance.

### Darts order-of-play maintenance

- At every daily fixture audit, check the official PDC tournament order of play and a separate match schedule or live score source. Where the PDC announces individual matches, replace the corresponding generic session rows with all named player pairings, preserving the published match order, session start, broadcaster and source links. Do not retain duplicate session-only rows for complete match lists.
- Check published match counts (e.g. four matches per Round Two session). Use source-attributed approximate match times with `estimated_start: true` if the precise times depend on earlier matches; do not claim exact kickoff confirmation. The independent audit reports `matched_estimated_slots` separately from `exact_start_times` and flags missing matches, session/order mismatches and estimates presented as confirmed times.
- The 22–23 December Round Two lineup has 16 individual matches; the 27 December onward order still needs official confirmation. On every audit revisit `darts_sessions_awaiting_order_of_play` in `data/source-health.json`, including future sessions. Avoid speculative winner or session assignments when sources disagree.

## Native standings and draws (22 December 2026)

- **Tables & draws** opens an internal directory with all 14 configured football competitions. Fixture-level Table / View draw buttons open the corresponding native view. Desktop and mobile share the rendering module; the PWA caches the last successfully retrieved data.
- `data/competitions.json` contains ranked tables including played, won, drawn, lost, goals and points; the group stage tables for international tournaments remain available after the competition. `fetch_competitions.py` checks ESPN standings with Sky Sports fallback for supported leagues every fixture refresh (six times per day). Source, season, checked time, and failed refresh status are shown. Reject incomplete standings, duplicate teams/ranks, inconsistent stats and regressions; preserve previous data on failure. Point deductions are not recomputed. Review the expected team counts at season rollover.
- `data/darts-draw-seed.json` contains the official 2026/27 PDC draw ordering and verified results. The bracket derives each subsequent round from confirmed winners; pending slots display possible opponents. The refresh checks Dave.Sport for complete final set scores, rejects ambiguous, invalid or conflicting scores, and keeps previously verified results when unavailable. The daily audit should independently check official results and maintain the seed, especially if the source markup changes. No other darts tournament is mapped to this draw.
- Data is periodically refreshed, not a point-by-point live feed. Source checks and audit corrections are recorded with their timestamps. At the next World Championship replace the draw seed with the new official 128-player order, season and results (never carry forward old tournament results).

### Results in the fixture sheet

- Today’s selected local day retains completed fixtures. Confirmed NFL, football and darts scores appear between the participants; the Results tab offers this calendar week and the previous week only (Monday–Sunday, at most 14 dates). The collector requests that history and the next-week fixture horizon; older dates roll out each Monday. Historical coverage depends on the provider and verified supplements. On an explicit source/date failure, retain previously published final scores within that same rolling window, preserving provenance and labelling them as last known data. Fresh records take precedence; unconfirmed past games are not assigned final scores. A past estimated start is not evidence that a darts match has finished.
- `darts_results.py` joins exact participant pairs in the same World Championship season to the final, bracket-validated set scores in `data/competitions.json`. It preserves fixture IDs, times, TV channels and the overall fixture refresh timestamp. A dedicated GitHub Actions job has five-minute scheduler opportunities during World Championship playing hours, with a ten-minute minimum interval between provider checks for started, unresolved named fixtures (six-hour grace after estimated start). The full fixture refresh uses the same throttle as a fallback. GitHub schedules may be delayed or dropped; each active scheduled/release run can dispatch up to eighteen bounded ten-minute follow-ups without holding the shared fixture-write lock, stopping on final completion or long backoff. This is a target, not a latency guarantee. The visible browser/app checks a small Pages-generated edition marker every 15 seconds for explicitly live matches, 30 seconds from 30 minutes before kickoff through four hours afterward, and five minutes when idle. New editions trigger a cache-revalidated fixture download; a five-minute full recheck covers stale markers. Hidden/offline pages pause, resume immediately, and back off on failure. Final-result collection is independent of foreground refresh; no point-by-point darts feed is required.


NFL final scores show (OT) only from explicit overtime metadata or a dated score-and-participant-matched correction. The collector retains previous verified final scores if a later incomplete response omits them (within the rolling window, except explicit cancellations/postponements), labels retained data, and accepts a new confirmed final. GAA club identities and colour swatches are sourced in data/gaa-crests.json; colours are illustrative, not crests.

- Darts match estimates can be later than the actual finish. A bracket-confirmed final may attach after the verified same-day session start, even before an estimated match start. Curated finals and field-specific source links take priority over cached draw scores; the collector retrieves only new final score facts, checks robots policy, uses HTTP validators when available, and backs off on errors and explicit rate limits. A centred live score pulses only for an explicitly live provider score checked within two minutes; older/untimestamped values stay readable as Last reported, and final scores never pulse. The 15-second app poll does not create live upstream data. A licensed or permissioned live darts feed remains unvalidated; no paid feed is enabled.

- Fast darts final checks: `sources/darts-refresh-state.json` records last actual attempt/success, next eligible request, errors, newly found scores and conditional request validators. No-change/failure checks update health only; only verified changes to fixtures or the draw trigger a Pages deploy from the darts workflow. Full refresh checks are subject to the same persisted state and shared concurrency lock. PDC Europe terms prohibit automated scraping; official results are manually cross-checked. Dave.Sport terms prohibit copying at volume; this job retains only newly completed score facts with attribution, does not archive provider pages and respects robots and server limits. If no compatible source is available, preserve the last verified data.

## Active score refresh (28 December 2026)

- The renamed **Refresh active sports scores** workflow runs independently of the six-times-daily schedule/TV/standings collection. It has ten-minute scheduler opportunities year-round and up to 18 bounded ten-minute follow-ups when eligible matches remain (or are about to start). It makes requests only for started unresolved football, NFL and configured rugby matches within six hours; one request per league/date per due check, with a five-minute minimum and backoff. Darts continues its existing ten-minute source throttle and bracket validation in the same workflow. GitHub may delay/drop scheduled runs; five–ten minutes is a target, not a guarantee.
- The collector matches exact fixture category, date, kickoff and participant pair (with explicit aliases), reverses score orientation if needed, rejects ambiguous matches, preserves final scores and fixture metadata, and skips cancellations. Full fixture retrieval now preserves scores while merging curated fixtures. NFL uses the US scoreboard date for overnight games. Source failures/unmatched results remain in `sources/score-refresh-state.json` independently of the fixture audit. Only changed results cause Pages publication.
- Rugby scoreboard league IDs corrected to numeric IDs for Six Nations (180659), URC (270557), Premiership (267979), Top 14 (270559) and Champions Cup (271937), based on the community ESPN reference at https://py.sportsdataverse.org/docs/rugby/reference/site. Actual feed coverage must still be verified; international/Nations Championship remain outside rapid polling until identifiers are confirmed. A dated broadcaster-verified Harlequins–Northampton final is recorded in the verified supplement.
- GAA has no authorized automatic feed configured. The official Foireann Open Data API requires approved club-scoped access, and broader GaelicScore.ie data requires a licence. API-Sports rugby is another keyed candidate. No credentials have been requested, no paid subscription enabled and no unapproved scraping added. The collector accepts dated verified GAA final scores in the fixture supplement (goals–points notation), and reports unsupported active matches for manual audit. Golf/F1 coverage entries are not match scores.

## Reliability pipeline (December 28, 2026)

One scheduled writer (`darts-results.yml`) replaces competing cron jobs and self-dispatch chains. Five-minute cron opportunities are best-effort, not a guaranteed SLA. Active scores are checked first, with six-hour active and fourteen-day hourly recovery windows, then the affected league's upcoming fixtures are reconciled after a new final. All supported leagues receive an hourly three-day incremental check. The four-hour full refresh still validates the rolling three-week calendar and TV data. The old full-refresh workflow is now a manual dispatcher. Conflicting writes are retried from current main instead of rebasing stale snapshots.

The current PDC Worlds bracket generates confirmed next-round pairings on verified calendar dates. Unknown session/order remains explicitly TBC; the official PDC order parser only accepts completely enumerated sessions whose names match the validated bracket, and retains last-known information on denied access, parse failure, or disagreement. It is not a guarantee of upstream HTML availability. The current season mapping must be replaced for later tournaments. Session broadcasts are labelled separately from generated match rows.

The mobile settings panel reports collection health, missing results, source status and coverage limitations. Green means a checked window, not complete coverage forever. Independently maintained inventories remain scoped, and the WSL scoreboard adapter is added. Known-invalid rugby endpoints are skipped; the dated Sky rugby final-score fallback is conservative and permission/markup dependent. GAA, golf, F1 and snooker still require validated recurring providers for fully automatic results; their existing verified data is retained. The app does not invent a result, kickoff, channel, or fixture when a provider lacks evidence.

### Independent validation and deployment (December 28, 2026)

- Hourly bounded Sky football dated fixture/results pages, the NFL season fixture/results page and a recent rugby comparison are checked independently of the primary scoreboard. Explicit final results can repair a missing score when category, date and both teams match uniquely. Kickoff/score conflicts, unmatched fixtures, empty pages and access failures are reported in `data/independent-audit.json` and mobile Settings; they do not silently overwrite confirmed scores. A missing candidate needs official confirmation before insertion. UK channel listings do not confirm Irish viewing rights.
- The PDC parser tolerates DOM-split date/session/round labels and completed score rows, but requires a complete named session. Unannounced order stays TBC.
- The rolling data writer commits the version marker alongside the actual feed. The repository's observed built-in Pages deployment handles pushes; the duplicate custom Pages deploy is manually invoked only for recovery. No five-minute delivery guarantee.
- The official 2027 F1 race dates and start times are stored with venue time zones converted to UTC. Qualifying and sprint dates/times will be entered only when individually verified. Automatic F1 results and golf TV coverage remain unverified. Foireann requires club administrator approval for API access; Snooker.org requires an approved X-Requested-By identity. Neither is assumed to be available.

The live independent audit revealed provider spelling aliases and an outdated NFL schedule entry (Philadelphia/San Francisco) after a league-announced reschedule. Exact aliases now reconcile those known cases, and a nearby-date disagreement is flagged instead of creating duplicates. A conservative Irish TV comparison requires a fixture-specific Ireland listing AND Sky's broadcaster listing, with exact clubs/date/time; current confirmed festive channels are also curated separately. A public GAA score comparison requires explicit official date, competition and both teams with goals–points scores, but the public site may render the data client-side; this is not a replacement for approved Foireann access.

F1 classifications are checked via the public non-commercial Jolpica F1 API, with explicit result attribution and CC BY-NC-SA 4.0 licensing. The official fixture times remain authoritative. Off-season source checks are daily; started unresolved race sessions can be retried hourly. Future classifications cannot be end-to-end verified until race sessions take place. This integration assumes the site remains non-commercial.

### 28 December follow-up: tournament coverage

The venue's published World Darts Championship three-cell date/time/session table is now an independent order-of-play fallback, requiring all named players to match the bracket and the entire session to be present. Explicit placeholder rounds remain TBC. This adapter is a candidate until live runtime validation. Official PDC data takes precedence; no cross-session partial mixing.

The Masters 2027 first round is enumerated with eight independently corroborated dated match starts (Jan 10–13). TNT Sports holds Irish rights; the specific channel is TBC. These are curated verified fixtures, not a proven recurring snooker feed. Two TGL broadcasts are included with verified live coverage start and sourced Irish viewing information; a discrepant possible replay on Jan 6 is excluded. No tee times inferred from TV coverage.

### Rugby fixture identity and independent result audit

Explicitly map the observed ESPN legacy names (Cardiff Blues, Bristol Rugby, Montpellier Herault, Bordeaux) and Sky result aliases (Castres, Clermont) to the same clubs. Match only within a competition, Dublin date and 30-minute kickoff window. Keep the dated verified fixture as the display row and its confirmed home/away order; reverse primary scores when necessary. Deduplicate identical provider IDs before combining curated schedules. Independent inventory checks now identify alias duplicates and home/away disagreements, and the result audit reports unique matches, unmatched fixture names, ambiguous duplicates and score conflicts by competition rather than counting parsed rows. No unverified scores are invented.

### GAA club finals post-result reconciliation

The dated Kilkenny/Munster GAA announcements and independent HoganStand fixture list confirm the three named January hurling finals. Only the two falling within the current date window are published immediately; the senior final enters the rolling window automatically. Dates, venues, TG4, and county names are source-backed; actual crests and colour palettes without evidence remain blank.

Football final slots (16–17 January) are separately recorded from the agreed dated HoganStand and The42 schedules. The single collector runs a knockout reconciliation immediately after primary/manual score checks and after the independent official GAA result check, and on full rebuilds. It requires two distinct completed, source-attributed semifinal results for the same competition and computes winners as three points per goal plus points. No tied or missing result invents a finalist. Derived finals retain predecessor IDs and result evidence and survive rollover of their semifinals. The dated official result parser rejects premature matches and 0–0 placeholders; actual semifinal advancement must be verified when games occur, and broader GAA source coverage remains incomplete.

The rugby merge now also resolves a three-way duplicate only if the independent verified fixture agrees exactly with at least one primary record's start and home/away and the candidates contain no contradictory final or cancellation. Otherwise the alias ambiguity stays visible for review.

### Dated Irish football coverage reconciliation

For December 30, the current FotMob Ireland guide and December 28 Irish Times listings agree on Fulham–Arsenal (Football), Manchester United–Sunderland (Main Event), Newcastle–Forest (Sports+), and Villa–Liverpool (Premier League); the dated Sky Group announcement also corroborates the first three. Sky Tennis and Golf are real fixture-specific allocations, not category inference. Ipswich–Chelsea's stream is confirmed while the additional linear Cricket listing remains disputed. Preserve that dispute instead of asserting an unsupported linear channel.

The same exact category/date/club/kickoff matching is now used for the 24 dated Championship Irish listings on December 29 and January 1; stream-only rows use a distinct label and do not receive a linear channel number. Five January 2–3 Premier League listings were verified. A newer recurring guide disagreement cannot silently overwrite a dated cross-checked Irish listing; it appears in the audit for review. These are manual dated evidence records, not an automated FotMob adapter; recurring Irish TV coverage still requires verified authorized sources.

### Rolling independent football coverage

Each hourly independent audit checks the four urgent dates (yesterday through two days ahead) and at most two rotating dates from the 21-day fixture/results window. Unchecked dates outrank stale dates, with dates already containing fixtures prioritised among equally old checks; even an apparently empty day eventually receives a check. Retained date reports carry their original timestamp and a retained flag. The audit reports competition/date source and sheet counts, unique matches, timed and final-score evidence and recall only for observed source pairs. An unobserved competition with sheet fixtures is explicitly flagged, never counted as a zero-fixture success. No date coverage is claimed outside completed checks.

### Masters result-triggered quarter-finals

The four 14–15 January Masters quarter-final pairings and times are independently listed by Snooker.org and World Snooker’s dated tournament schedule. A single collector reconciliation now creates the exact named quarter-final only after both predecessor results are sourced completed best-of-11 scores (exactly six frames for the winner, fewer for the loser). No result or opponent is guessed. Manual verified score ingestion also includes the dedicated snooker and GAA fixture supplements, and confirmed snooker finals survive full refreshes. The quarter-final sequence is tested offline; automated result-source coverage and actual January advancement cannot be marked complete before the tournament. Semi-final/final order and exact sessions remain pending verification.

The first expanded football audit exposed four Belgian Pro League provider-name mismatches (Charleroi, OH Leuven, Westerlo, La Louvière and Union Saint-Gilloise variants), not four missing matches. The aliases are explicitly competition-scoped. The rotating checker prioritises a previously partial date once after a parser/alias version change so the fix can be verified without repeatedly re-requesting failed dates.

Mobile data health separates actual passed dated inventories from observed independent competition/date windows, partial checks, unobserved fixture dates and pending kickoff times. A reference file, a stale retained check, or an empty source does not establish complete current coverage. A successful response is not a guarantee of complete results.

### 29 December afternoon: darts recovery and scheduler evidence

The actual scheduled collector runs at 04:43:35 and 13:09:16 UTC were 8h 25m 41s apart; the second finished successfully, and its Pages deployment finished at 13:10:41. The five-minute cron is best effort, not a five-minute result guarantee. No competing cron or self-dispatch chain is added. The 13:09 snapshot had no finals for the afternoon session.

Two dated finals (Crabtree 4–2 Leung and Hopp 2–4 Chisnall) are recorded in the verified draw seed, each independently supported by Flashscore's Day 16 report and The Sun. Previously bracket-validated prerequisite scores are retained with their original provenance so the seed is independently coherent. The bracket now yields Soutar–Crabtree on December 30; the session remains TBC until official named order is published. Chisnall's opponent depends on the evening result. The third afternoon result was not verified when this change was prepared.

The dated official PDC Day 16 article provides six named matches across two sessions, including a mixed Round Three/Four session. Added a bounded fallback when the tournament tab is empty or incomplete, with full per-round counts, duplicate-session conflict rejection, tournament scoping and access/retry backoff. The article URL is only used on its published date; future articles must be verified before use. Offline regression against the published named order is not direct runtime retrieval evidence. Earlier venue runtime coverage was 15 named rows; the official tab remained unparsed. Keep coverage and scheduler latency acceptance items open.

The Day 16 recovery [PR #40](https://github.com/Keithc5/TheSportSheet/pull/40) passed [CI](https://github.com/Keithc5/TheSportSheet/actions/runs/52562298732), [collector](https://github.com/Keithc5/TheSportSheet/actions/runs/52562430495) and [Pages deployment](https://github.com/Keithc5/TheSportSheet/actions/runs/52562553411). Production data commit 2f7e31d: 345 entries, 44 darts entries and 30 darts finals, with both recovered scores and the named Dec 30 Soutar–Crabtree match TBC present; score-version matches the feed. Official tournament and the day article both returned empty/unparsed at runtime, while the venue returned 15 named rows. Automatic recovery was not demonstrated for either corrected result. The public Match Centre schedule is now another bounded, robots-checked candidate; unparsed article/Match Centre responses back off six hours. The Jan 2/3 date-heading-only session format is covered conservatively, and historical regression fixtures are frozen at their observation cutoff so later live finals do not stop the collector. No future match session is guessed.
