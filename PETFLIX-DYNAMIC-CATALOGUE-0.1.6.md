# Dynamic Catalogue 0.1.6

## Scope
Fix the two Cricky property previews, which previously capped output at the original curated seed count (eight luxury and four renovation). Both now target eight titles plus See All, when sufficient eligible distinct metadata exists. The rotating preview uses indexed local SQLite data, bounded to 32 candidate records per render, retaining the existing curated anchor policy. Full walls remain uncapped by preview size.

Contextual classification adds residential project evidence and vehicle title/synopsis exclusions. Automotive restoration in a home garage should not qualify as residential renovation; incidental car references in a genuine home remodel can still qualify. Applies to classified property groups, not a globally deleted or blacklisted title. Curated seeds remain trusted. Rule-based classification still requires visual validation. No new discovery requests required to reclassify.

A separate quality_members_v3 snapshot and paired bridge.quality-v3 checkpoint preserve the existing 0.1.5 snapshot, raw titles, cursors and provenance. The original, 0.1.4 and 0.1.5 restore choices remain available. Exact previous bridge verification, active Cricky and paired writes retained. No credential, profile, child policy, playback, skin or generator changes.

## Verification
80 local unittest cases passed (69 previous, adapted to the v3 membership table, and 11 new contextual/preview/rollback-preservation cases); Python compilation, addon XML and ZIP CRC validated. Git blob matches locally built archive. On-device title relevance, preview size, and performance remain unverified.

## Test
Install over 0.1.5 in idle Cricky. Select Apply refined walls and previews, confirm, restart Kodi once. Inspect catalogue (read only) for classified totals. Check both property rows for eight actual titles plus See All, where sufficient eligible titles exist, and check full walls for irrelevant automotive titles. Check artwork, scrolling, ordinary TV and movie playback if convenient. No need to rediscover or clear cache, rebuild widgets, or reapply the previous progressive patch. Restore 0.1.5 refined walls if necessary.

## Remaining performance work
The 0.1.5 diagnostic verified the Reality include has returned to its original structure, with unrelated XML changes and unchanged saved layout fingerprint. Do not overwrite the current generated file with the old checkpoint. Reviewed upstream AF3 3.7.3 standard-widget generator and Skin Variables TemplateDocument/ShortcutsTemplate flow. Permanent progressive loading needs a version-pinned, scoped source-generation integration and regeneration/profile-isolation tests rather than another generated-file overwrite. This release intentionally does not implement that change or claim faster cold loads. Preserve the AF3 upstream upgrade strategy. New visible property categories, unattended refresh, and other-profile rollout also remain pending.
