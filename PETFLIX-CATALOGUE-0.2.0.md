# PETFLIX Catalogue Engine 0.2.0 / LazyWall 0.3.2 RC

Combined, supervised Xbox performance candidate. Install Catalogue Engine 0.2.0 and LazyWall 0.3.2 RC in idle Cricky, then fully quit and restart Kodi. Existing 0.1.0 StreamRow migration and SQLite database remain unchanged; do not reapply or reset them. The original LazyWall default.py and resources are byte-identical to 0.3.1, preserving the existing Reality Collections bridge's exact-source check.

Reality Collections already reads its curated public metadata from disk. It is not migrated or rewritten. New menu item "Time Reality TV widget routes" measures individual approved saved widget directory requests, up to 12 sequentially with cancellation between requests. It is not a full skin or artwork render benchmark. Report the rows and times, and compare first and second opens of Reality TV and a discovery See All wall after a restart.

LazyWall caches eligible adult TMDb Helper public directory pages in the existing profile-local SQLite database as visited. Original directory URLs and pagination are preserved. Other routes, Guest, and children use their previous fetch path. No video files are downloaded. First uncached pages and artwork loading can still take time. No changes to playback, credentials, Trakt, skin, profile policy, or curated collection metadata.

Idle refresh is OFF by default and opt-in separately in each verified adult profile. Leave it off during baseline testing. When enabled it considers only previously saved eligible StreamRow widget pages that are stale but still readable in the existing cache, only after 180 seconds idle and no active player, with ten-minute spacing and a six-attempt service-instance limit. It does not crawl entire catalogues or refresh all LazyWall pages. The user can disable it from the same menu.

Validation: 19 local fixture tests of the new modules passed (mocked Kodi and cache interface), Python compilation of the new modules passed, and both ZIPs passed entry CRC validation. Existing engine.py and LazyWall default.py were compared byte-for-byte against the published originals. Actual Kodi/Xbox performance, service startup and profile regression testing remain pending.

Rollback: disable idle refresh if enabled, reinstall the retained LazyWall 0.3.1 RC and Catalogue Engine 0.1.0 archives and restart. Do not select "Restore previous Catalogue Polish" unless deliberately rolling back the original StreamRow migration. No database deletion needed.
