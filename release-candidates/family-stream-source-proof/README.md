# PETFLIX family stream source observation 0.1.0

Prerequisites: user reports existing family viewing is entirely through TMDb Movies. The earlier parent-only synthetic local clip passed native exact source observation and stop polling; the installed TMDb Movies static review found independent source resolution and metadata labels. A local movie/episode test is not representative of the intended viewing workflow. This new executable is a distinct, passive runtime observation of **ordinary TMDb Movies playback**. It does not repeat the clip or YouTube trial.

## Xbox, supervised in Cricky
1. Install manual ZIP in Cricky from the regular installer page. Keep all existing switching, curated, cloud and Ria packages.
2. With no playback running, open Add-ons > Program add-ons > PETFLIX Stream Source Proof. Confirm the parent-only observation.
3. When the ready notification appears, return Home and start one normal, lawfully available TV episode through the usual TMDb Movies route within 90 seconds. Do not select unrelated titles or playlists. Let the episode run for about 10 seconds after it starts.
4. Send screenshot of the resulting **PETFLIX Stream Source Proof** dialog, then stop the episode normally. The monitor never stops playback. If no video is observed by 90 seconds or the profile changes, it reports a bounded failure or exits. It is not a running service and does not change settings.
5. The report exposes only fixed category labels, native ID-presence booleans, counts and a comparison of three previously observed source fingerprint prefixes. It deliberately does not print title, hostname, ID values, playing path, request URL, cookies, settings or family account information.
6. If the source is opaque or a local dispatcher, this is a precise indication that an independent provider identity receipt is not exposed by native playback alone. A recognized host family only identifies a plausible resolver dependency, not which movie or episode is playing. Kodi's native ID fields can be attached metadata and do not authorize a child. Review the actual resolver boundary before offering any scoped protected stream.

There is no child playback route, grant, source resolution, playback dispatch, stop, persistent diagnostic file, or provider account configuration. The tool reads only three bounded source code members from the installed add-on path; no credentials or settings are read. It classifies the exact source in its own local memory and releases it on completion; ordinary add-ons may independently log provider data, so do not upload logs.

## Tests
Run `python3 test_candidate.py` and `python3 build.py`. Local tests exercise domain suffix/spoof protection, redacted reports, identity-presence-only semantics, profile change, unexpected multiple starts, playlist, early end, source changes, start callback absence, and no dispatch/stop/settings calls. No live stream network request or actual provider identity is tested by these fixtures.
