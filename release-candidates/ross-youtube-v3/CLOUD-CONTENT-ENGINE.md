# Approved architecture: cloud-first Ross content engine
Supersedes local automatic maintenance deployment in FAMILY-ACCEPTANCE.md. Do not register the Xbox maintenance scheduler.
Baseline: 0.5.41 recovery, 2210 eligible titles, 3589 assessed identities, IE/US/GB/CA/AU. Preserve existing snapshot, decisions, metadata and layout.
## Sources of truth
Ross Trakt account: movie/TV history, progress, ratings and watchlist. Verify actual account binding before import; never use adult history.
PETFLIX D1: Ross YouTube playback events captured by supervised Kodi playback integration, idempotent event ingestion, progress and channel preferences. YouTube Data API for metadata/discovery, not personal watch history.
## Cloud processing
Reuse existing Companion Worker/D1 after read-only capacity and schema audit. No paid services, new recurring costs or credential exposure. Port rating rules with parity fixtures; bounded resumable jobs, rolling five-day reassessment, daily discovery and recommendations subject to verified free quotas. Season/episode eligibility must be independently assessed; no blanket show approval. Preserve parental decisions and existing adult recommendation jobs.
## Distribution
Private versioned validated catalogue, authenticated read-only device access, atomic local replacement after validation, last valid cache subject to expiry. Startup/profile-entry sync with bounded latency, no heavy Xbox processing. Prompt revocation enforcement independent of restart; fail closed for playback authorization. Never ship adult credentials to child devices.
## YouTube
Approved hero, official channel logos, separate long-form/verified Shorts, age-filtered discovery, deduplicated approval requests, parent-only decisions, no blanket video approval from channel approval. Track only necessary viewing events; no autoplay or unapproved playback. Preserve existing whitelist and approvals.
## Release gates
Audit existing backend and free-tier headroom first. Migrate baseline securely without publishing child history or secrets to GitHub. Verify policy parity, quota budget, account isolation, snapshot validation, interruption recovery and actual Xbox performance. Keep current 0.5.41 and rollback intact. No production deployment until tests pass.
