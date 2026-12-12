# Dynamic Catalogue 0.1.5

## Accepted baseline
0.1.4 expanded wall pilot: 158 stored records at last discovery report; both expanded walls worked on Xbox. User approved relevance, discovery scheduling, preview refresh and performance refinement. Category classification is heuristic and requires on-device review.

## Changes
- Local classification snapshot, with strict premium-property AND transaction signals for luxury listings; separate residential renovation, investment and house-hunting groups. Original raw records, existing curated titles, discovery cursors and provenance retained. Both raw property buckets can contribute to each classified group; deduplicate TMDb ID within group.
- Existing two Cricky property walls use classified memberships. Investment and house-hunting candidates appear in diagnostic counts/samples only; no new skin routes yet.
- Fixed-size cached previews retain two luxury/one renovation curated anchors, rotate qualified results by UTC day when widget reloads, fill gaps with original curated entries. No network request by the discovery layer at render time. Does not forcibly refresh live widgets at midnight.
- Within equivalent page/depth priority, select source jobs by smoothed observed first-addition rate; seed detail jobs prioritized. Bounded 24-request manual batches and credential consent unchanged. First-addition attribution is order dependent.
- Separate quality bridge checkpoint; accept exact original or prior verified 0.1.4 bridge, retain original checkpoints, restore prior expanded walls or original walls. Both bridge copies patched in lockstep. No skin, profile nodes, child controls, playback or credential changes.
- Read-only progressive XML comparison checks current Cricky generated Reality include and its variables against verified original/trial, distinguishing other XML changes from target changes; no auto-repair. Existing saved layout identity and checkpoint guards retained.

## Verification
69 local tests passed (44 regression, 25 new); Python/XML/ZIP validation and exact three patch anchors checked against original repository bridge. Tests use synthetic metadata, not on-device database. No measured cold-load improvement yet.

## Install / validate
Install over 0.1.4 in idle Cricky. Select Apply refined walls and previews; builds classification using existing SQLite metadata without discovery requests. Restart once, inspect both walls/preview sizes and relevance. Select Inspect catalogue (read only) for counts, and Inspect progressive XML (read only) for skin comparison. Test cold/warm timing and normal adult playback. If HOLD, stop and send report. Restore 0.1.4 expanded walls available. Continue multi-source discovery manually as desired; snapshot rebuilt after batch. No skin rebuild or cache clearing. Automatic refresh, new visible categories, dedicated skin and full-profile rollout remain pending.
