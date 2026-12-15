# PETFLIX Fast Switch — design review

Status: HOLD for Xbox deployment. No runtime changes.

## Architecture decision
Upstream ProfileManager.cpp PrepareLoadProfile stops service add-ons and PVR, then network services; LoadProfile unloads settings and texture/database state, switches profile path and initializes destination state. FinalizeLoadProfile reloads add-ons and services. Exact installed Xbox version still needs matching. A skin or Python add-on cannot override this native lifecycle through supported APIs. Retain native profiles and PINs; do not simulate profile isolation or force-kill threads.

## Controlled preparation contract
Keep existing selector. Before dispatch, verify idle playback, unchanged source profile, target allowlist and supported participant versions. A participant must stop admitting new work and acknowledge only when all owned workers and writes are drained. Monitor flags alone are insufficient (Managed Switch 0.1.0 failed). Use expiring preparation leases and cooperative resume on cancel, timeout, or PIN rejection; no persistent disabling. Unknown readiness is HOLD, not success. No credentials or PINs in coordinator. Native authentication remains authoritative. Dispatch at most once; after dispatch no claim of cancellation or watchdog recovery if Kodi GUI/process is blocked. Do not retry automatically. Preserve caches, account state, parental policy and rollback.

## Evidence and next implementation gates
Match installed Kodi version and selector package source; inspect exact installed TMDb Movies, YouTube, Embuary Helper and TMDb Helper worker lifecycle. Establish supported participant pause/drain/resume contracts before integration. Test admission races, in-flight writes, timeout, cancellation, stale acknowledgements, duplicate requests, profile changes and restart. A mock coordinator is not live proof. Do not publish installer until actual adapters and recovery are reviewed.

## Guest release blocker
Ricky and Guest both exhibited four named shutdown timeouts in a failed transition. Timeouts explain latency, not necessarily the indefinite freeze. Guest must independently pass cold login, native authentication/cancel, usable Home, return transition, playback/resume and separate Trakt activity. Test all six profiles and child restrictions; no adult data leakage. Measure selector latency and PIN submission to interactive Home separately. Keep configuration alignment on hold until stability acceptance. No Codex, no recurring cost, no automatic updates or main branch changes.
