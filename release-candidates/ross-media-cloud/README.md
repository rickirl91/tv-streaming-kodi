# Ross cloud shadow / supervised player compatibility — 0.5.50~rc1

The original supervised candidate started from the exact published 0.5.41~rc1 recovery ZIP, digest 7afe8dbc8a73016c8bbb9f9b41d6e85b24f6f3b9929a50183ecf22515f7c82b4. That earlier baseline did not activate YouTube, unrestricted or general streaming movie/TV playback or automatic cloud replacement. The 0.5.50 changes are documented at the end of this file.

## Reproduce

From the repository, run:

    python3 release-candidates/ross-media-cloud/test_candidate.py
    python3 release-candidates/ross-media-cloud/build.py

Build output is under release-candidates/ross-media-cloud/build/. GitHub Actions verifies and builds only a candidate artifact; it does not publish to the installation page. The explicitly reviewed original members changed by the current build are the Cricky parent setup/title information, add-on version, Ross directory/wall paths and Ross watchdog service source predicate. The original lease guard, local movie pilot, catalogue and recovery implementation and all other original files are byte-for-byte unchanged.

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

## Supervised exact-source playback proof (0.5.44)

The actual TMDb Movies 1.1.382 report shows native dispatch of URLs returned
by separate resolvers, with movie/show metadata attached independently. A
requested TMDb ID, provider file ID, display label or URL cannot establish the
actual movie/episode content. Do not send those opaque URLs into the protected
watchdog, use adult credentials, or enable arbitrary add-on playback.

This candidate adds a **Cricky-only** supervised native source test from the
existing parent setup menu. First choose **Play the bundled test clip**: a
14-second original synthetic H.264 diagnostic generated with FFmpeg colour bars and running timecode;
its exact SHA-256 is 284ec90559702de734e8c72620350e1d0003bc44c5ae215f341188827570e736.
It is not associated with a movie/episode, and no title permission is inferred.
Keep Cricky idle; no multi-item playlists. It verifies the clip, launches one
native local source, requires one AVStarted and a matching playing file for six
seconds, safely stops its own source and reports counts/status only.

Optional parent-only tests allow an explicitly parent-attested lawful local or
SMB file for a fresh eligible movie or TV show. For TV, exact season, episode,
provider episode ID, show ID, air date and name are checked in the TMDb season
response, using the existing parent metadata credential or a one-use masked
credential. Season/episode metadata does not establish age suitability. The
parent confirms the actual file's identity and suitability. The source path
and size/mtime are checked before and during the test; this is not a
cryptographic content attestation for a parent-selected film. A changed
catalogue, mismatched source, unexpected playlist/start or profile change fails
the proof. The test stops only its own matching source in the same parent
context and must not stop unrelated playback. No binding, grant, source URL,
credential, setting or title permission is persisted.

The original 0.5.41 directory, existing local movie pilot and watchdog are
byte-for-byte unchanged. No general movie/TV, episode or YouTube playback is
enabled for Ross, and no production Cloudflare service is changed. Actual Xbox
acceptance is required before considering child integration. A supported
streaming integration still needs trustworthy independent provider identity
and source provenance, not a local-file proof alone.

## Reuse the adult playback request contract (19 December 2026)

User reported that Ross search excludes an adult-only title, but ordinary movie and TV playback does not currently work. The family uses TMDb Movies rather than local media. Keep the existing guarded catalogue, native locks and existing recovery installed. The separate passive stream-source monitor is optional, not a playback requirement.

`proof/tmdbmovies_direct_contract.py` reads only the installed TMDb Helper player definitions and the already reviewed entry.py from the private local backup. It identifies exactly one direct identity-bearing TMDb Movies route for a movie and an episode when available, rejects search, multi-step/fallback, other add-ons, ambiguous identity fields and unsafe request templates, and verifies a synthetic exact-ID request round trip in memory. It prints only fixed field labels and source anchors, never raw route strings, settings or credentials. This is a new request-boundary check, distinct from the earlier final native dispatch anchor report. It does NOT run the player or authorize a child; the actual resolver response must still be bound to the selected source. No additional Xbox installer is required for the contract check.

Run `python3 proof/test_tmdbmovies_direct_contract.py` and `python3 proof/tmdbmovies_direct_contract.py --backup "$HOME/Library/Application Support/TV Streaming Backup/backups/candidate-20261214T082412Z-fa659ed4.zip"` from the candidate directory. The templates in offline tests are synthetic and not a claim about the live installed add-on. If no single exact candidate is present, review the specifically identified route instead of allowing an unrestricted player or search call.

## Supervised adult exact-request runner

The actual backup confirmed a unique movie template with exact TMDb ID, and an episode template with canonical TMDb show ID, season, episode and a separate encoded show-name parameter. The checker now recognises only conventional show-title field aliases, bound to documented show-name variables in episode routes. The new `proof/tmdbmovies_adult_playback.py` prepares public test fixtures from these exact saved definitions, checks the reviewed entry.py fingerprint and locates the unique matching mode branch. It reports the branch's bounded parameter reads and source call anchors. No arbitrary player route is accepted.

Run the proof without `--supervised` for offline preparation. With `--supervised`, only on the trusted home LAN while the parent watches the Xbox, it prompts locally for the Kodi HTTP credentials, verifies the active Cricky profile and enabled TMDb Movies 1.1.382, checks that the player is idle, and asks before initiating each ordinary one-item Player.Open request. Cars (2006) and Bluey S1E1 are public test identities, not claims about provider availability or child permission. Only use legally available sources. The parent must stop playback or dismiss dialogs manually. The runner does not stop any player, switch profiles, try another provider, or retry a failed RPC. Credentials and source URLs are never printed or saved. The local HTTP Basic connection is limited to the known private LAN endpoint; it is not encrypted or suitable for remote networks.

This test is not a trusted streaming resolver. Even a matching Kodi title, exact request, observed playback and one playlist item do not prove the actual media content. Provider-side fallback and version-equivalent live source differences remain possible. Keep child playback blocked and existing watchdogs unchanged until independent source binding and live child acceptance exist. The production recovery ZIP, Cloudflare flags and all profile settings are unchanged. GitHub CI runs the existing regression suite plus offline mocked adult proof tests only.

## Adult playback acceptance and exact source-chain inspection (19 December 2026)

Actual supervised Xbox playback using the saved adult templates (commit cb07cd09726818b370420f652eae72a0738e589d): Cars (2006) **PASS**, active video observed, matching player metadata, opaque HTTP source, no multiple-item playlist. Bluey S1E1 **PASS by parent visual confirmation**; automated RPC polling did not observe active video, possibly because the parent stopped it before polling. Both exact requests reached the reviewed entry.py mode branch at line 1806, calling list_sources at line 1808. The episode uses tv_show_title={showname_url}. Neither result proves independently bound final media identity or authorizes a child. Do not repeat these adult playback tests merely to obtain the polling result.

The next required dependency is the exact installed list_sources implementation and its source-selection/resolution callbacks. `proof/tmdbmovies_source_chain.py` starts from the reviewed entry fingerprint and mode branch L1806, resolves local definitions and imports inside only the installed add-on, traces bounded matching calls and static callback mode comparisons, and reports redacted relevant AST expressions, field labels and source anchors. It does not import or execute the backup, inspect profile/settings data, contact Kodi or a provider, or print arbitrary string/numeric literal values. Unresolved dynamic/import bindings remain evidence gaps; a static source call or metadata label remains insufficient for child playback. Run locally against the existing private backup; do not upload the raw backup. No profile, playback policy, production deployment, or published installer changes.

## Restricted request adaptation — installed player.py source evidence

The user's actual backup source-chain report from d0e8fd2865dbece3ac5251e41fbe10db1f297e0c establishes entry.py L1806/1808 -> resources/lib/playback/player.py sha256 prefix bd28b8b053f69264, list_sources L5187. The normal route permits custom episode input (L5220–5224) and title search yielding a replacement TMDb ID (L5231–5240), alternate numbering, cached pack continuation, provider-label fallback and a source-results window/autoplay selection. Therefore exact request identity does not remain invariant through the normal entry point. Adult playback acceptance is unchanged.

`proof/tmdbmovies_identity_lock.py` adds an immutable exact-request lock and an experimental private AST clone of the actual list_sources function. It verifies the backup source fingerprint, recognizes the existing resolver-only input only if its structure and fixed values match, blocks the reviewed custom episode and title-search branch bodies ahead of their dialogs/search, wraps supported local identity writes including alternate season/episode numbering, rejects unsupported identity rebinding, and inserts rethrow handlers for lock denials before inherited ordinary exception handlers. It tests original request, rewritten ID/episode, immutable params, and simulated revoked authorization on saved public test templates. The actual source clone is compiled only, never executed, persisted, installed, or copied into GitHub; tests execute synthetic functions only. It reports exact source lines and limited resolver-only branch API anchors without printing literal secrets or private URLs. This is a feasibility adaptation, not a complete security boundary. Normal add-on globals, provider calls, finally handlers, cache side effects, independent provider media identity and ongoing native playback enforcement remain unaccepted. No initial child route, grants, or published installer changes. Do not treat cloned request identity as verified final media.

### Actual signature compatibility correction

The iMac backup test at f7e9b4512e311bc7e47713f8cbb65fd140fcc29b confirmed the expected player.py fingerprint and existing resolve_only input, with a branch at L5288, then held before clone compilation on the overly strict source signature check. The compile-only private clone now rebuilds an explicit required params/lock signature without evaluating the original default expressions, decorators or annotations. If the original has variadic containers they are preserved by name but any extra arguments are rejected before request binding. Additional named parameters remain held. Omitting a decorator in a compiled preview is not permission to omit its runtime behavior; review original semantics before execution. The proof reports fixed signature shape, bounded redacted resolver/handoff expressions, compile compatibility and both saved-template lock fixtures independently even if another check holds. The original source is unchanged and no live add-on code is executed.


## Existing adult streaming feasibility checkpoint (19 December 2026)

The actual installed 1.1.382 source report at a5dbb98ce396974765f999b778827bab990d4939 confirmed two exact-request templates, with 53 other templates excluded. Both return URL/filename/title-derived records rather than independent, authenticated asset identity. One reviewed provider request explicitly disables TLS verification. The other does not establish a trusted response-to-media binding. The independent source verifier remains unconfigured. The parent's 30/30 fixture run and earlier 44/44 exact-worker/provider-template fixture run passed, but neither proves live provider identity. The supervised adult Cars and Bluey playback is evidence that adult playback works, not that child playback is safe. The installed adult streaming path is held; do not weaken source binding or TLS, or repeat the same static scraper tests. A lawful provider with independently verifiable content identity, or explicitly parent-attested local media, remains a separate workstream.

## Parent-reviewed full catalogue import (0.5.45~rc1)

Build on the verified 0.5.41 recovery ZIP, preserving the previous parent tools, local movie pilot, watchdog and all existing playback code. The optional Cricky-only setup menu **Import full cloud catalogue (parent review)** uses the independently flag-controlled sync-preview endpoint, not the legacy catalogue reader or movie-grant endpoint. It takes only the verified HTTPS Worker origin and a masked dedicated read-only Ross media token, never saving either input.

The importer checks the existing recovery catalogue and synopsis cache, disallows conflicting local policy or interrupted transactions, runs the full-coverage planner with the exact installed validator, and displays only counts. Nothing is written during preview. Incomplete/stale cloud assessments, missing local identities, older assessment timestamps, unreconciled parent decisions, identity mismatches or decreased synopsis coverage all hold the import. After explicit parental confirmation it obtains a second current manifest and requires the same evidence version/revision, replacement digest and report, with unchanged local catalogue and synopsis hashes. It preserves local parental decisions, favourites, regional scope, page and unassessed pending keys. No unrelated settings or credentials change. Only the Ross snapshot is written using the original recovery transaction, verified private checkpoint, in-flight journal and read-back; the existing rollback/recovery tool remains available. A no-op import creates no new checkpoint. Cancellation, low memory, profile/context changes and expired manifest are checked before and during the transaction.

Run `python3 release-candidates/ross-media-cloud/test_adopt.py` from the repository root. Tests use the exact recovery implementation, synthetic Worker manifest and disposable local profiles, including checkpoint restore, interrupted-write recovery, changed cloud evidence, local races, revocation, expired evidence, parent decision conflict and no-op behavior. Actual Xbox and live Worker acceptance remain pending; this is not automated background sync, general child playback, or authorization to change production flags. Do not install over a newer live version or enable the preview route until deployment and full catalogue completeness have been separately verified.


## Supervised provider proof checkpoint (20 December 2026)

The iMac proof at abb39d2dcfae17e483baf9af55e4da0d3cc3ec77 returned
`PROVIDER_SETTING_EMPTY`: one reviewed source, one master settings file, two
candidate setting references, one matching empty value, no usable HTTPS
manifest. No provider request was attempted. GitHub verification workflow
50601145052 completed successfully. This confirms only that the inspected
backup does not supply the reviewed manifest; it does not identify the live
adult provider or contradict successful supervised adult playback. Do not
repeat the manifest search, guess an endpoint, or treat an opaque URL as
independently verified. Keep child playback grants disabled and leave all
existing parental locks, watchdogs and recovery behavior unchanged.

The independent cloud catalogue work can continue without resolving streaming.
Run the already implemented `proof/full_adoption_rehearsal.py` against the
dedicated D1 configuration and a disposable copy of the private Ross backup.
The script stops on incomplete assessment coverage and does not change deployed
flags or live Kodi. On full coverage it checks the exact pinned Worker contract,
current recovery validator, two current snapshots and rollback of only the
temporary catalogue. Deployment and actual Xbox acceptance remain separate.


## Ross exact episode selection (0.5.46~rc1, 20 December)

Initial executable episode-navigation pilot, built on exact 0.5.41 recovery
and retaining all cloud import and source proof tools. In idle Cricky choose
**Prepare Ross TV episodes**, pick an eligible show and one aired season, and
use the existing parent TMDb metadata credential (or a masked one-use input).
Only bounded metadata is written atomically to the Ross-local preview cache:
show ID/title/date, season, exact episode number, episode ID, title and air
date. No token, provider URL, credential, policy or playback setting is
written. The cache expires after seven days; it is not episode-level content
certification. Replacing the one-season preview is explicit.

Prepared TV tiles in Ross directories and poster walls open the local
episode list. Routes reject arbitrary parameters, non-TV IDs, substituted
episode IDs, stale metadata and revoked catalogue eligibility. Episode rows
are nonplayable: the selection contract rechecks current eligible show and
cache. Unprepared titles retain the existing preview behavior. The recovery
watchdog, local movie pilot, parental settings, catalogue and all YouTube
modules remain byte-identical; only the parent menu and the scoped directory
and wall paths change. No adult player changes. Parent confirmed ordinary
TMDb Movies automatic source selection rather than manual picking; do not
disable adult autoplay or treat a TMDb request as a verified media source.
Actual child playback and Xbox episode UI are still unaccepted.

## Protected native local movie and episode playback (0.5.47~rc1, 20 December)

This implements a real native source handoff, not another scraper inspection.
The optional **Manage verified local media** parent setup action in idle Cricky
binds up to 64 exact eligible movie/episode identities to parent-verified,
lawfully available **local files only**. Episode bindings require the existing
fresh prepared episode cache and individual parental confirmation of the
actual file and its suitability. No HTTP, scraper, plugin, playlist, network
credential or external fallback is accepted. The existing separate single
movie/SMB pilot remains available unchanged.

Ross movie directory/wall choices and the exact episode browser use the
new local-only selection route, carrying identifiers rather than file paths.
The route independently rechecks parent binding, current eligible catalogue,
exact episode metadata, file existence/size/mtime and native video container
header before resolving the exact file. Unbound titles remain nonplayable.
The updated service retains the original lease guard and existing local pilot
predicate; for a separately bound local file it checks current policy,
binding, file stamp and header during playback. A removed binding, expired
catalogue/episode cache, changed file or unexpected playlist causes the
existing watchdog to deny playback. Profile context is rechecked before
stopping so the new path does not intentionally stop an unrelated adult player.
The code assumes local files are parent-controlled; size/mtime and container
header are not cryptographic content identity or semantic moderation, and
polling is not a pre-display security boundary. Do not bind a filename alone.
The cache remains one show/season at a time; a changed or expired cache holds
episode playback until refreshed. New bindings are off by default.

Offline tests execute the actual packaged native route and watchdog functions
against the original synthetic fixture copied into disposable local files,
without real Kodi or network playback. Regressions cover wrong identity,
revocation, stale policy, substituted file, malformed routes, disguised
playlist and parent context. The packaged ZIP is built deterministically from the
exact 0.5.41 recovery and is not published by CI. Adult playback routes,
catalogue recovery, local pilot, lease guard and YouTube code remain
unchanged. No Cloudflare flags, accounts, credentials or profile locks change.

The family currently uses automatic HTTP-source selection in TMDb Movies.
The parent recording confirms that configuration, but no independently
verified and lawfully available streaming source has been established.
This version does **not** make those streams play in Ross or Ria. Do not
install it just to retry the existing HTTP-source playback. A suitable
streaming backend is still required; parent-supplied authorised local media
is a usable optional fallback only after actual Xbox acceptance.


## Parent-supervised existing-player compatibility (0.5.48~rc1, 20 December)

The parent accepts residual opaque-source content mislabelling risk for
supervised movie/TV viewing, rather than requiring independently attested
provider media identity for this particular trial. This is a separate,
disabled-by-default compatibility path, not replacement of local playback
or authorization for arbitrary child streaming, Ria or YouTube.

In idle Cricky choose **Arm supervised streaming test** from Ross parent
setup. Only Cars (2006) and Bluey S1E1 (Magic Xylophone) are supported in
this trial. For Bluey first prepare season 1 with the existing **Prepare
Ross TV episodes** option. Both need current eligible catalogue metadata.
The parent confirms supervision and authorised access using services with
certificate verification enabled. A private one-use selection expires in
15 minutes; the Ross curated video add-on root shows the armed test.
Select it once. The existing TMDb Movies player must be enabled within Ross
and match the reviewed installed source fingerprints and exact saved player
request template. No credentials, account state or provider settings are
copied or modified. No new scraper, source selection algorithm or fallback
route is installed.

The service consumes the arm before dispatch, verifies profile/database
context and ongoing catalogue identity, requires the expected player
metadata, exactly one AVStarted, one unchanged native HTTPS source without
embedded authentication/headers and no multi-item playlist. It allows up
to 750 ms of matching metadata and source before AVStarted, holds after
60 seconds without start, and ends the session at stop, mismatch, new
AVStarted, revoked/changed arm, catalogue change or profile change. It
runs the existing watchdog outside that bounded session. No source URL is
added to PETFLIX logs or saved; the existing player and Kodi logging are
outside this guarantee. The HTTPS check does not attest upstream resolver
TLS, legality or the contents of an opaque stream. Prior source inspection
found a provider implementation with disabled TLS verification. Do not run
a real test through an unverified or unauthorised provider, and do not
enable such a provider or weaken TLS to obtain a pass.

On normal observed playback ending the root reports OBSERVED_THEN_ENDED.
OBSERVED_METADATA_ONLY means a source matched the observable conditions,
not independently verified actual media identity. If the test stops or
does not start, report the fixed status and what appeared on the TV; do
not share logs, URLs, credentials or sensitive playback data. Offline tests
cover the actual packaged watchdog and synthetic session/selection fixtures;
actual Xbox playback, provider compatibility and normal child autoplay
remain unaccepted. No production flags or settings changed. Once a lawful
compatible source passes, consider the wider supervised catalogue path with
the parent; this one-use fixture is not intended as the daily interface.



## 0.5.49~rc1: supervised arming compatibility repair

Xbox 0.5.48 showed a generic HOLD after choosing Arm Cars in idle Cricky;
the parent confirmed Cars is visible in Ross's catalogue. This does not
identify which installed-player gate failed. The revised parent arming
screen states the precise fixed check code (catalogue identity, known source
member missing/changed, invalid definition, dispatch mismatch, etc.) and
never reports raw paths, templates, URLs, credentials or exception strings.
The child-facing denial remains generic.

Search only the previously reviewed saved player locations and bounded
installed resources/players JSON, including nested packaged definitions.
Canonicalize equivalent named query fields whose ordering alone differs.
Hold on conflicting, substituted or unreviewed templates; no selection
from multiple different definitions. When **no** TMDb Movies movie template
is present, the Cars test alone may reconstruct the previously verified
exact movie request contract from the immutable, fingerprint-matched
installed source: a single static mode literal, exact run_plugin branch
and list_sources call, fixed movie type and exact TMDb/IMDb/title/year
binding. A missing/ambiguous dispatcher, changed source or incompatible
saved definition still holds. No new resolver or provider mechanism.
Episode tests still require a matching existing template.

Offline tests include real parser/AST/definition discovery on synthetic
files, equivalent reordered definitions, nested resources, missing-template
recovery with known source, unreviewed/ambiguous rejection, source-change
rejection and fixed parent HOLD messaging. The one-use arm, catalogue gate,
HTTPS observable source gate, native watchdog, separate profiles, local
playback and YouTube controls remain unchanged. Production child playback
remains unaccepted. Use only a supervised, lawfully accessed service with
certificate verification enabled. This compatibility repair does not prove
which gate failed on the actual Xbox or verify stream contents/provider TLS.

## 0.5.50~rc1 — Ross catalogue playback candidate

This opt-in candidate adds direct movie and season/episode selection from the
existing Ross catalogue, using the existing TMDb Movies player configuration
for parent-authorised media. It leaves adult profiles, cloud policy, YouTube,
Safe Search, local-media playback, the recovery ZIP and the old supervised
diagnostic unchanged. In idle Cricky, open the Ross parent setup and select
**Enable / disable Ross movie and TV playback** once. The existing saved parent
TMDb metadata key is required; it is used only for exact ID/title metadata.
It is not a streaming credential, and is not copied into the child profile.

The daily route checks the enabled flag, current profile, catalogue eligibility,
exact metadata and episode identity, compatible existing direct player
definition/dispatch, and the player's enabled status. Fixed file fingerprints,
line numbers, version strings, and per-title parent arming are not required
for the daily route. The optional old diagnostic retains its original checks.
Metadata lookups for playback run off the watchdog thread. TV season lists
load on demand; the existing bounded episode cache holds the selected season.
The daily selector passes only a catalogue key or exact episode identity,
never a source URL or arbitrary plugin path.

The existing session/HTTPS/metadata checks and native watchdog remain in
place. A matching title reported by the player is not independent source
provenance or a guarantee of actual content. Parents must use authorised
services and supervise initial acceptance. The add-on does not modify
external player settings, certificate checks, source selection or credentials.
A missing/disabled player, absent or incompatible episode player definition,
metadata mismatch, catalogue revocation or playback metadata mismatch holds.
The parent feature switch disables daily playback; 0.5.49~rc1 and the accepted
0.5.41~rc1 remain unchanged rollback options.

Offline candidate suite: 55/55 passed (43 existing + 12 new tests);
local proof suite: 29 passed, one live-environment test skipped.
Xbox playback, resume, Trakt and child navigation acceptance remain untested.
Do not promote to production until those checks pass.

## 0.5.51~rc1 — wall focus and playback failure reporting

After the first 0.5.50 Xbox test, Kodi and PETFLIX both reported playback
failure but there was no observed starting notification. The actual failed
gate remains unknown. This candidate keeps the authorisation, metadata,
transport and playback checks unchanged and reports fixed redacted stage
codes in the selection dialog or service notification (eight seconds).
It also adds a direct RunPlugin context-menu action for eligible streaming
movies so the widget's normal click path can be compared with the catalogue
wall and Safe Search. No player settings or provider mechanisms are changed.

The wall now queues selection unconditionally after appending or trimming
items, waits briefly for the GUI queue, and retries once if needed.
If catalogue ordering changes, the same eligible title is restored instead
of restarting at the first page. Tests model the delayed GUI focus reset for
forward append, forward trim, backward prepend, and policy reordering.

Offline acceptance: 62/62 candidate tests (55 previous plus seven new);
local proof suite 29 passed and one live-environment test skipped.
Xbox focus and actual playback remain unaccepted. Manual testing only.
