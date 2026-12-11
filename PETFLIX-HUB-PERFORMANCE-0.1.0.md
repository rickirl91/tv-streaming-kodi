# PETFLIX Hub Performance 0.1.0 — catalogue stage 0.2.1

The Cricky probe measured 12 listing routes at 0.31–0.44 seconds apiece while the full Reality hub took 25 seconds initially and 20 seconds on return. One route was not timed. These are separate measurements; do not infer an exact skin-only delay.

Install this companion in idle Cricky with Catalogue Engine 0.2.0 and LazyWall 0.3.2 retained. No cache clear or engine reapply. Open Program add-ons > PETFLIX Hub Performance > Inspect trial readiness. HOLD means no change to that component; report it.

The preview trial uses AF3's native widget_limit field for verified eligible unsorted standard StreamRow poster/landscape rows in the uniquely located Reality hub only. It caps the displayed preview at 9 items including the existing See All tile (where first-tile ordering is retained); any existing lower limit is preserved. Full directory, artwork data, row count, order, wall and other profile configurations are unchanged. This is a reduced-preview experiment, not progressive row loading. A guarded exact-source check on the native AF3 generator must pass before applying. The add-on requests a Skin Variables rebuild only after a changed preview file has been verified. Allow it to finish, then quit/restart.

The independent click trial checks the exact upstream AF3 3.7.3 Includes_Widgets.xml Git blob fingerprint. It adds a native RunPlugin action for Cricky's marked See All tiles with the two known launch routes and excludes that condition from the original click overrides. Other items and profiles retain original click rules. This may HOLD on a custom XML variant. On-device success is not yet demonstrated.

Each operation has an exact original/trial checkpoint, refuses changed files, and a separate restore command. Apply preview first, measure Reality twice, then apply click trial and retest See All, normal TV and movie playback. Do not enable idle refresh during timing.

19 local fixture tests passed; Python compilation and ZIP integrity checks passed. Kodi GUI behavior, full cache coverage and performance are unverified. Curated collection expansion, true scroll-triggered row initialization and widget retention remain outstanding; do not confuse the preview limit with complete optimization. No modifications to child policy, Trakt, playback code, catalogue databases or branding.
