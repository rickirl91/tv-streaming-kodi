# PETFLIX family release gates
## Catalogue
Recovery 0.5.41: 2210 eligible, 3589 assessment records, zero deferred. Home, Movies, TV, providers and YouTube catalogue passed on Xbox. See All and Search pending.
Next: guarded incremental maintenance, durable cursor, five-day reassessment target, new movie/show discovery, separate season/episode safety checks. No relaxed ratings or timestamp shortcuts. No interference with playback or switching.
## YouTube
Approved design: cached featured approved unwatched long-form video, official channel logo tiles, landscape long-form rows, vertical Shorts rows (verified classification), separate channel pages.
Discovery: age-filtered metadata and artwork only. Selecting unapproved video/channel queues a deduplicated parent request; no playback. Parent-only Companion approval/rejection; channel approval does not grant blanket video playback. Reject channel blocks its content; reject video hides it. Sync without restart; fail closed on stale or unavailable authorization. No autoplay or unapproved hero. Preserve existing approvals and whitelist.
Acceptance: actual Ross profile, supervised playback and negative tests, no adult credential exposure. Verify direct routes, stale/revoked approvals, autoplay and profile isolation.
## Switching
Native adult PINs and child settings locks retained. Six-profile switching acceptance required.
No recurring cost, no Work/Codex. Preserve rollback and existing configuration.
