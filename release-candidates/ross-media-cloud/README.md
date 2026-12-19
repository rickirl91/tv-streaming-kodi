# Ross cloud shadow / movie grant proof — 0.5.42~rc1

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
