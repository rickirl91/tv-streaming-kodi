# PETFLIX Xbox audit · 12 December 2026

**Deployment gate: HOLD for stability changes.** Native Guest navigation was observed through dialog close and LAN loss. The actual stopping worker and completion of the destination profile remain unverified. No add-on, setting, lock, profile, cache or database was changed by the audit.

## Verified baseline

- Authenticated Kodi JSON-RPC responded with `pong`. All six expected native profiles were returned. The audit started in Cricky, with no active player.
- AF3 3.7.3, Skin Variables 2.3.20, TMDb Helper 6.22.8, Generator Performance 0.1.0, Catalogue Engine 0.2.0, Automatic Catalogue 0.1.0, Curated 0.5.39~rc1, Next Episode 0.2.6. Source reviewed on GitHub starts from `4dc4325`. Installed version labels cannot verify any installed file's hash.
- Kodi returned 250 installed add-on records and 17 entries in its service-type query. 13 entries were enabled in Cricky. The RPC report includes dependency records. A service declaration and enabled flag do not establish the running worker set.
- Across the 52 sampled baseline observations, Kodi reported 1,925–1,983 MB free, 1,344–1,402 MB used and 6–21% CPU. Four sequential RPC reads took 25–327 ms per sample. The starting window was a text viewer, so these are responsiveness readings, not Home or playback benchmarks.
- Ordinary authenticated RPC worked. HTTP 401 on both allowed session log downloads prevented validation of the actual native teardown sequence, network timeouts, database locks and repeated skin loads. The existing on-console Guest Diagnostic remains the lowest-friction log fallback.

## Native transition evidence (UTC)

| Time | Observation |
|---|---|
| 21:08:17–21:08:23 | Numeric dialog reported by Kodi. Cricky still active and TMDb Helper monitor flag set. |
| 21:08:26–21:08:29 | Numeric dialog gone. Native Profiles window visible in the last two successful queries. Cricky still active, TMDb Helper monitor flag set. |
| 21:08:38 | First timeout completed, after a request began approximately 3 seconds after the last good sample. |
| 21:08:51 | One connection closed without a response, with continued timeouts afterwards. |
| 21:11:33–21:11:38 | The last profile sample got a reset. Minutes after the last successful profile sample, the end-of-watch log requests again received authenticated RPC preparation followed by HTTP 401 on download. The active profile was not confirmed after the connection returned. |

Upstream Kodi queues native profile loading after authentication and starts teardown by stopping service add-ons before it stops network services. A sustained RPC interruption is consistent with entering teardown, but does not independently prove whether the Guest PIN was accepted, which service stopped or whether Guest loaded with HTTP unavailable. The settled destination was never returned during the observed interruption. Report the physical result and compare a marked previous-session log with a successful transition. [Kodi window IDs](https://github.com/xbmc/xbmc/blob/master/xbmc/guilib/WindowIDs.h), [native PIN gate](https://github.com/xbmc/xbmc/blob/master/xbmc/interfaces/builtins/ProfileBuiltins.cpp), [native profile lifecycle](https://github.com/xbmc/xbmc/blob/master/xbmc/profiles/ProfileManager.cpp).

Earlier logs documented five-second termination waits, including TMDb Helper. Managed Switch's acknowledgement only established that its monitor cleared flags. The older parser can miss Kodi's explicit “script didn't stop in 5 seconds” diagnostic and conflates a child-thread wait with a termination timeout. The maintenance parser now separates the invoker ID, emitting log thread, abort notification, child wait and actual timeout in its redacted report. This fixes a diagnostic gap. It does not fix or reproduce the underlying handoff by itself. [Kodi Python invoker implementation](https://github.com/xbmc/xbmc/blob/master/xbmc/interfaces/python/PythonInvoker.cpp).

## On-console previous-session evidence

The operator confirmed the Xbox screen froze. Guest Diagnostic 0.1.1 showed an unmarked, untruncated `kodi.old.log` ending at 21:08:51.725, in the same interval as the LAN disconnect. The report counted 7 matches for its combined “Python termination timeout” category across the whole session, 28 directory failures and 9 Python errors. The photographed directory failures recur in bursts roughly ten minutes apart before the switch. Treat them as a separate background symptom until their route and effect are verified.

- 21:08:12 and 21:08:25: informational shutdown-category matches name TMDb Helper. At least the first predates the observed numeric dialog, so it cannot be attributed to post-PIN teardown.
- 21:08:35: an error names TMDb Helper and a separate informational shutdown-category match lacks add-on attribution.
- 21:08:40, :45 and :50: unattributed errors recur five seconds apart. A service-stop entry appears at 21:08:50. These timings support investigating sequential Python shutdown waits, but the sanitized 0.1.1 output loses the message and invoker identifiers required to prove that pattern.
- “Skin load begins” is a broad text match and cannot establish that the skin was rebuilt or reinitialised at each hit. There are no explicit Guest profile references in the older report. That does not determine the PIN or profile result.

Preserve this previous-session log. Inspect the same log with Guest Diagnostic 0.1.2, after verifying the diagnostic add-on checkpoint if an install is needed. The update distinguishes logged worker waits from actual termination deadlines and groups explicit invoker IDs. No additional switch or restart is needed to inspect this file. Even with invoker attribution, a targeted runtime change needs evidence of the work blocking shutdown.

## Diagnostic checkpoint and follow-up

A fresh encrypted Xbox export passed the backup receiver's per-file verification (35,024 files, zero collection issues). The installed Guest Diagnostic 0.1.1 source was compared byte for byte with the original installer, including its manifest. The rollback installer was staged separately and ZIP-verified. No other add-on declares it as a dependency in the exported manifests. The verified archive remains private. This checkpoint supports restoration of the diagnostic add-on and does not establish full Kodi disaster recovery.

Diagnostic 0.1.2 has a shutdown-only view retaining an invoker alias, a recognized add-on-relative entry point, and the explicit deadline when present. Nine targeted tests passed. The verified package was staged on a temporary, local Xbox installer after the checkpoint passed. Inspect the preserved previous-session log without switching profiles or restarting. No runtime fix is authorised for deployment until the blocking work is attributed and the affected files can be reverted. The verified newer export also maps the live service inventory to real extension entry points, including TMDb Helper's distinct `resources/service.py`, `resources/plugin.py` and `resources/script.py`.

## Service triage

| Evidence | Interpretation and next check |
|---|---|
| TMDb Helper enabled, monitor flag set before loss | First candidate for matching a service/invoker ID to the prior termination waits. Separate the Python entry point, child waits, artwork/detail jobs and already in-flight network I/O. |
| Curated watchdog enabled | Release source starts a watchdog and subordinate thread. Remote catalogue work is gated to Ross. Preserve both safety enforcement and the existing profile policy. Recheck waits only if its invoker appears in a matching failing trace. |
| Automatic Catalogue and Catalogue Engine enabled | Released code has abort-aware idle waits and conditional public metadata work. Enabled status cannot establish that either was refreshing during the attempt. Compare saved status and timing while idle before investigating overlapping requests. |
| Next Episode and Guest Progress enabled | Released code has abort-aware monitor loops. Next Episode can start a catalogue worker during playback; Guest Progress gates its state by profile. Verify current Guest tracking route before any change. Up Next and the separate Local Progress service were disabled in the live inventory. |
| Remaining enabled entries | Trakt, YouTube, the two Embuary entries, version check and installed provider services. Attribute actual starts/stops before treating any as redundant. |

No repeatable link has been established to in-flight metadata, artwork downloads, SQLite locks, or service duplication. The 30–60 s successful switch timings and approximately 10 s cold / 1 s warm Reality timings are historical estimates. No new before/after speedup was measured. Preserve the accepted generator, preview counts, full walls, native PINs, child settings and all catalogue update restrictions.

## Backup and validation

The available 30 November backup is historical and predates the live build. A read-only archive summary found 73 versioned add-on manifests and 12 service declarations. SQLite integrity passed for all 16 top-level Kodi databases in the Cricky/master and Guest scopes. The distinct archived thumbnail scopes contained roughly 390 MiB (Cricky/master) and 31 MiB (Guest). This does not establish current SQLite locking, current cache usage/efficiency or recovery. No new recovery point was needed for this read-only session, and no existing backup was modified. Do not apply a shared-file or lifecycle patch without a new verified affected-file checkpoint and a practical rollback.

Eight new maintenance-focused local tests pass. With the temporary directory normalized, full discovery ran 221 tests with the same 31 errors observed in the pre-change 213-test baseline. The errors include missing archived installer fixtures and unrelated test setup failures. This is not a clean full regression result. Live authenticated access, profile enumeration, inventory and the single switch trace are verified. Correct/cancelled/rejected native authentication outcomes, destination Home, restart, playback, resume, separate Trakt activity, parental restriction attempts, later hub performance and automatic catalogue expansion have not passed acceptance.

Continue from [PETFLIX-MAINTENANCE.md](PETFLIX-MAINTENANCE.md). Start with the live Guest outcome and the redacted previous-session log. Only after a confirmed failing or successful comparison should a runtime fix, skin migration, cold-load change or further catalogue rollout be considered.
