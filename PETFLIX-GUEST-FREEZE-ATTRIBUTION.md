# Guest freeze shutdown attribution

Diagnostic 0.1.2 read the preserved unmarked `kodi.old.log` on Xbox (985 parsed headers). The physical freeze and earlier LAN loss align with four explicit Python invoker deadlines. IDs are local aliases from this report.

| UTC | Invoker | Entry point | Observation |
|---|---:|---|---|
| 21:08:12.022 | 5 | plugin.video.themoviedb.helper/resources/script.py | Waiting for worker, no stated deadline |
| 21:08:25.048 | 6 | plugin.video.themoviedb.helper/resources/script.py | Waiting for worker, no stated deadline |
| 21:08:35.445 | 7 | plugin.video.themoviedb.helper/resources/service.py | 5 s deadline |
| 21:08:35.445 | 8 | plugin.video.tmdbmovies/resources/lib/service.py | Waiting for worker |
| 21:08:40.459 | 8 | plugin.video.tmdbmovies/resources/lib/service.py | 5 s deadline |
| 21:08:45.519 | 9 | plugin.video.youtube/resources/lib/service.py | 5 s deadline |
| 21:08:50.523 | 10 | script.embuary.helper/service.py | 5 s deadline |

First to last expiry spans 15.078 s. Each expiry states a five-second timeout; elapsed switch time is not the sum of those deadlines. The four services are confirmed contributors to shutdown delay. The log does not show the blocked source lines or establish what kept Guest Home from appearing. Earlier helper script waits belong to separate invokers. The 49 skin-start text matches are too broad to count actual reloads.

## Exact installed source review

- TMDb Helper 6.22.8 starts its item-detail endpoint via a separate script and holds a query database context around its service monitor. Cron, artwork and item work can outlive an acknowledgement. The verified installed public-metadata request guard matches the existing Switch Performance patch byte for byte and still allows requests already in flight to complete.
- TMDb Movies 1.1.382 starts multiple cooperating workers from `entry.run_service`. The top-level monitor then calls the local streaming server's stop path in a finally block. Both a worker wait and a blocked teardown call remain plausible. The source does not establish that the local streaming server was active during this attempt.
- YouTube 7.4.4rw+unofficial.4 runs playback-thread cleanup before HTTP server shutdown and provider/context teardown. Existing player cleanup can wait five seconds per worker. The HTTP path has two-second joins and its own per-handler cleanup. No log evidence establishes which ran or whether any YouTube media was playing. No credential, history, HTTP or playback setting should be changed to infer the answer.
- Embuary Helper 2.0.8 already uses an abort-aware monitor wait. Its service also performs synchronous library/artwork work and has a settings-restart path. Neither is identified as the blocking call by the old log.
- The reviewed Kodi shutdown sequence waits for the main invocation and its Python workers. The archive and the report identify entry points, not thread stacks or blocked operations. Do not disable these components or replace their loops based only on lifecycle timing.

## Decision

Hold a runtime fix until the blocked phase is identified. Prepare a fingerprint-gated trace with fixed begin/return markers around the existing service and teardown calls. This can separate a call that did not return from a returned service whose interpreter still holds workers. No source changes have been applied to the Xbox in this step.

## Offline phase tracing

`petflix_shutdown_trace.py` generated five verified original/instrumented source pairs from the exact encrypted Xbox backup. Syntax validation passed for all five. Five focused tests passed for marker order, exception flow, logging failure, ambiguous anchors and fingerprint protection. The renderer writes to a new private folder, preserves the five original files, and does not access the Xbox. Do not copy its output into the working Kodi installation without a guarded installer and verified restore, as the source files span four add-ons. The original source bytes and private archive are not committed.

Run from the checkout with `python3 tools/petflix_shutdown_trace.py "/path/to/private/candidate.zip" "/path/to/new/private/trace-output"`. Run the focused source tests with `python3 -m unittest discover -s tests -p test_petflix_shutdown_trace.py`. The current log has already been captured. A separate supervised attempt would be required to exercise the traces.

## Xbox trace installation HOLD

The Xbox verified five original source files and zero instrumented. Trace 0.1.1 failed at the transaction-lock directory with errno 13 / WinError 5. Trace 0.1.2 failed at exclusive lock-file creation with errno 13, using the same checkpoint lock path. Both failures occur before the installer reads or replaces any service file in the transaction. The matching read-only fingerprints and the prior private backup remain available. No phase-traced switch was attempted.

The errors establish denial at that location. They do not establish whether Kodi permits a compliant checkpoint workspace for this installer. Do not remove the transaction lock, change Xbox access controls, or keep testing lock variants in that location. Preserve all originals and retain the guarded installer source.

If a further Guest comparison is needed, use Kodi's built-in debug logging for one supervised native attempt with LAN watch active. Leave component-specific HTTP and JSON-RPC logging off. Keep the PIN on Xbox and raw log local. Use the existing diagnostic to inspect the redacted shutdown window, then restore the previous debug-logging setting. Native logs can improve service ordering and worker attribution. They cannot guarantee the operation-level coverage the five-file phase instrumentation would provide. [Kodi logging settings](https://kodi.wiki/view/Settings/System/Logging).

## Native fallback LAN result

The second supervised native attempt displayed Kodi's numeric dialog, then the native Profiles window under Cricky at 22:11:03.674 UTC. The first timeout completed at 22:11:12.781. No Guest sample or successful reconnection was observed through the final probe at 22:15:46.112. Both end-of-watch log requests timed out. Physical outcome, marker placement and debug log contents await the on-console redacted report. No trace source was applied and no SSH, remote shell or access-control changes were used.
