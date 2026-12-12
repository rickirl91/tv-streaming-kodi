# PETFLIX Edition — upstream maintenance and accepted baseline

## Accepted baseline (2026-12-12)
- AF3 3.7.3; Skin Variables 2.3.20; Catalogue Engine 0.2.0; LazyWall 0.3.2; Hub Performance 0.2.1. Repository baseline 9259051d7100029a6618917fad7d080cd2bb88ad.
- Cricky Reality cold 14s (first visit after restarting Kodi); warm 1s; fully explored return 1s. Ten functional checks pass; TV episode and movie playback not yet tested. Other hubs reported fast on warm visits, not timed.
- Preserve the full build backup and on-device original/trial checkpoints; this repository commit alone is not a full device backup.

## Upstream review
- Baseline upstream AF3 version bump commit: cdac3a643e013c51e4f6bb4fbc6fd79fd59a8201.
- Candidate: 643bdd911c188d8d7d8923ce236b439a0d637ebf (AF3 3.7.4, 2026-12-12; requires Skin Variables 2.3.21).
- Texture optimization commit dceb643d19f458f92797bbccc1d9e1b801cb8532. Upstream describes lossless PNG optimization and recompressed JPEG assets. Performance gain on Xbox unmeasured.
- Compare: https://github.com/jurialmunkey/skin.arctic.fuse.3/compare/cdac3a643e013c51e4f6bb4fbc6fd79fd59a8201...643bdd911c188d8d7d8923ce236b439a0d637ebf
- Eleven upstream commits; Includes_Widgets.xml, Includes_Lists.xml, Includes_Objects.xml, Includes_Layouts.xml and addon.xml change. Existing version/source guards do not authorize a 3.7.4 migration.

## Maintenance design (proposed, not yet a compiled fork)
1. Record immutable upstream Git commit, dependency versions, license/attribution, and artifact checksum for each PETFLIX build. Preserve upstream license and notices.
2. Maintain changes as small reviewable source patches, not a series of opaque modifications to installed files. Separate branding, profile/navigation, See All, widget lifecycle, and catalogue code. Reapply only after source review and version-specific fixtures.
3. Build from a clean upstream checkout plus reviewed patches, never from the user's live settings or secrets. Preserve profile-specific data and avoid copying adult credentials into child profiles. Review all hardcoded AF3 addon IDs and Skin Variables node paths before using a new skin ID.
4. Candidate testing: use a backed-up isolated test configuration; do not activate unreviewed changes on the working Xbox. Compare cold/warm/fully-explored loading, memory/artwork, all navigation, both adult playback types, all profile locks and child restrictions. Roll back on regression. The new skin ID and data migration need a separate design/test.
5. Promote only after user acceptance; retain prior full install and settings backup. Upstream updates are selectively reviewed, never automatically applied to the live customized installation. No new hosting cost.

## Current property stage
Cricky-only add-on; no skin generator or node change. Expand full walls via verified title/year/poster metadata from existing installed TMDb Helper on supervised demand. Up to 9 new luxury and 8 renovation candidates, only uniquely matching records included. Preview remains 8 luxury and 4 renovation titles plus See All. Paired collection bridge files are fingerprinted and backed up, changed identically so existing collection repair wall checks continue to work. Independent restore leaves locally verified metadata available for reuse. No children/Guest or other adult data changes. 15 local tests run against actual extracted original bridge plus synthetic metadata; no Xbox validation yet. Cold-load settings inspection is read only; no cold-load speedup proven or claimed. Actual AF3 fork, migration and texture candidate deployment remain pending.
