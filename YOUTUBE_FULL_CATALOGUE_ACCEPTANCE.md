# Full approved YouTube catalogue — release requirements

Status: required, not yet accepted. Baseline client: 0.5.39~rc1. This document does not deploy a Worker or enable child playback.

## Coverage and caching

- Index all eligible historical uploads for approved channels, not only the first provider page or the most recent 50 items. For reviewed-only channels, expose only explicitly approved eligible videos; for trusted channels, still apply all existing eligibility and blacklist checks.
- Persist video IDs, channel IDs, title, thumbnail URL, publication date and available duration/format metadata in the shared catalogue. Store metadata, not audio/video media. Store bounded local artwork/page caches independently of authorisation.
- Initial backfill must checkpoint provider pagination per channel, resume interrupted work, deduplicate IDs, and distinguish incomplete indexing from a genuinely exhausted feed.
- Incrementally discover new uploads and revalidate existing provider metadata in accordance with provider retention requirements. Do not fetch whole channel histories every time a screen opens; retain cursor/checkpoint state separately from refresh state.
- Load only bounded pages in the Xbox wall; full catalogue coverage does not require holding the entire catalogue in memory. Show a clear indexing state, preserve selection, and resume pagination after additional results are available.
- Keep shared metadata and profile-specific favourites/history separate; never use cached metadata or progress as playback permission.

## Free-tier and parental constraints

- Zero recurring infrastructure cost; bound API calls, D1 row reads/writes, storage and retries, stop on quota exhaustion; never upgrade or provision paid resources automatically.
- Use indexed queries and small batches, avoid repeated full-table scans and a network request on every directional input. Cache hits should avoid provider calls. No unlimited backfill loop on the UI thread.
- Maintain current v2 policy compatibility until a coordinated protocol upgrade is verified. Preserve existing channel approvals, per-video approvals, blacklist, pause, and profile isolation.
- Recheck policy for display and fresh authorization for playback. Fail closed on missing/invalid policy or authorization. Independent child playback stays disabled until verified stream identity, revocation and route isolation tests pass.
- No production Worker deployment without explicit approval.

## Required acceptance

1. A fixture channel containing >50 eligible videos (including several historical pages) can be browsed through its final eligible item with no duplicates or missing pages.
2. Partial indexing survives restart; the UI recovers from a stalled tail without requiring repeated manual reopen. A terminal complete state is distinguished from a temporary incomplete state.
3. New uploads appear incrementally; provider removals, changed channel trust, blacklist and emergency pause are respected. Cached removed items cannot authorize playback.
4. Reopening cached channel rows and pages avoids redundant provider API work; measure API calls, D1 row reads/writes and storage on a realistic test catalogue. Establish explicit free-tier stop thresholds before rollout.
5. The wall retains three-column navigation, bounded in-memory pages, and selection across page transitions; existing adult profiles and child locks are unaffected.
6. Versioned Worker/client compatibility, rollback and live Xbox verification are required. No claim of complete backfill until measured per-channel coverage and provider exhaustion are confirmed.
7. Viewing progress/Continue Watching is a separate profile-scoped feature, recorded only for validated playback sessions; never treat supervised adult playback as child viewing history.

## Baseline findings

The released client wall has a four-page in-memory window, uses server cursors, and can mark itself stalled after one incomplete-tail recovery. Its refresh path does not explicitly clear stalled when a new cursor arrives. Earlier reviewed Worker code advances historical indexing on a head-page request; this is not evidence that the currently deployed Worker has the same implementation. Confirm live deployment identity before choosing the backend patch.

The next candidate should address backend backfill completeness and client recovery together. Do not present a cosmetic paging change as full catalogue caching.
