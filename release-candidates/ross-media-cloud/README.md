# Ross cloud shadow / movie grant proof — 0.5.43~rc1

This candidate starts from the exact published 0.5.41~rc1 recovery ZIP, digest 7afe8dbc8a73016c8bbb9f9b41d6e85b24f6f3b9929a50183ecf22515f7c82b4. It does not activate YouTube, general movie/TV playback, automatic cloud replacement or a new watchdog.

## Reproduce

From the repository, run:

    python3 release-candidates/ross-media-cloud/test_candidate.py
    python3 release-candidates/ross-media-cloud/build.py

Build output is under release-candidates/ross-media-cloud/build/. GitHub Actions verifies and builds only a candidate artifact; it does not publish to the installation page. The only modified original member is the Cricky parent setup menu, plus the add-on version; all other original files are byte-for-byte unchanged.

## Acceptance (after the verified Worker reader is ready)

Keep production grants off. In idle Cricky, run the usual Ross parent setup script and select Compare cloud catalogue (read-only). Enter only the verified dedicated content Worker origin and its dedicated masked reader token. It must not be a publisher, adult Trakt token or YouTube-policy token. No credential persistence, redirects or proxies. A failed request must not change the local catalogue. Compare counts: local eligible, cloud visible, common, cloud-only, local-only, local blocks present in cloud, cloud unrated without local approval, identity conflicts and missing matching local synopsis. Do not adopt a partial or conflicting cloud result. No cloud snapshot is saved.

The optional movie-grant check only verifies the existing parent-bound movie's current identity and short lease, with no playback. Only enable that route in a separately reviewed supervised environment. Keep the existing local/SMB watchdog unchanged. An expired/revoked/invalid grant cannot authorize a session. An exact movie key is not proof of the playing source. TV episodes have no grant route yet: show-level eligibility is not episode-level safety.

Rollback: the accepted 0.5.41 recovery ZIP remains on the usual installation page; this candidate makes no profile or catalogue migration. Keep existing backups and do not install on the Xbox before the live reader and actual source paths are reviewed.

wire-fixture.json was generated using actual Worker handlers in the Companion repository with synthetic data (scripts/ross-media-wire-fixture.mjs); Python tests verify it without a network request.

## Supervised iMac D1 wire proof (no deployment)

The first sweep is allowed to be incomplete for this test. Do not treat the
result as catalogue replacement approval. The live proof executes exactly one
bounded read-only SQL statement against the already-configured dedicated D1
database, capturing assessment rows, parent decisions and revision together.
It locally replays that snapshot through the pinned candidate JavaScript reader
(including scoped-token rejection and ETag handling), then validates the actual
wire response with the recovery ZIP's Python catalogue validator. The proof
prints counts only. Raw title/parent rows remain in process memory, not a local
snapshot or report. No API credentials, production flags, scheduled jobs,
permissions or Xbox files are changed. This does not test the deployed HTTP
endpoint or make a claim about actual Xbox compatibility.

Fetch the two candidate branches and archive this directory plus the pinned
recovery ZIP from the Kodi branch in a temporary directory. The Companion
repository must contain commit d0988cacb01392ba37dc963a6efb5f9844ac7ae0; its
exact reader files are archived by the proof. Then run:

    python3 release-candidates/ross-media-cloud/proof/live_shadow.py --cloud-repo "$HOME/Downloads/petflix-ross-cloud" --backup "$HOME/Library/Application Support/TV Streaming Backup/backups/candidate-20261214T082412Z-fa659ed4.zip"

The optional backup audit inspects only installed player definitions and bounded
add-on source code; it reports recognised movie/episode routes by add-on ID and
version and a small set of native resolution anchors. No raw player definition,
source code, credentials, settings, playable URL or family profile information
is printed. Source anchors are not authorization, source provenance or proof
of supported playback. Review the precise dependency before building a
protected adapter for legitimately available streams.

The offline regression suite (proof/test_live_shadow.py) executes the exact
SQL against a synthetic SQLite database and tests its revision, coverage,
authentication fixture parsing and inventory sanitization. A local optional
test also uses the exact Companion candidate Worker source via
PETFLIX_WORKER_SOURCE. Kodi CI uses the checked-in real Worker wire fixture,
so it does not need to access another private repository or the live database.

## Full-coverage migration preflight (0.5.43)

The new optional parent-only preflight uses the separate authenticated
/v1/sync-preview route. The companion/cloud candidate must have its separately
reviewed preview flag enabled; the usual catalogue reader and movie grants
remain independently controlled. A partial sweep gives a HOLD, not a
replacement snapshot. The full manifest carries rejected assessment keys,
timestamps, parental decisions and revision. The planner requires all old
local assessment identities to be covered, no older timestamps, exact parent
approval/block reconciliation, no title/date/kind mismatch and no decrease in
local synopsis coverage. Favourites and pending discoveries are retained in a
proposed replacement. The parent screen reports counts only and never saves
the proposed snapshot. All original recovery, local playback and watchdog
code remains unchanged. The new synthetic sync-wire-fixture.json was generated
by the actual Cloudflare candidate handler.

The targeted proof/tmdbmovies_boundary.py tool verifies the three original
TMDb Movies 1.1.382 source members against the user's backup fingerprints
before reporting native dispatch function names and bounded AST dependency
expressions. It redacts non-identity string, byte, and numeric literals;
does not inspect settings or perform requests; and never prints full source
or stream URLs. A source anchor or Kodi title label is not actual provider
provenance. Do not enable protected playback on the strength of the report.
