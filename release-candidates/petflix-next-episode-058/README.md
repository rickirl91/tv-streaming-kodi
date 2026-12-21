# PETFLIX Next Episode shared candidate — 21 December 2026

Manual install only. Baseline: curated 0.5.57~rc1 and Next Episode 0.2.6. No repository auto-update, Trakt credentials, player definitions, resolver/provider settings or child catalogue policy changed.

- Curated 0.5.58~rc1: a short-lived display-only next-episode offer derived from the exact selected and observed episode and the current eligible same-season cache; playback is still handled by the existing guarded catalogue selection. No season-boundary guessing. Adds a "Play approved episode" context action to isolate the intermittent startup dialog (not a confirmed fix).
- Next Episode 0.2.7~rc1: existing overlay extended to Ricky, Christine, Cricky and Guest, opt-in independently through existing exclusive autoplay setting. Ross reads only the curated episode offer (matching playback metadata required), uses the same overlay, and must explicitly select Play Next at End. No adult URL on Ross; no launch during active playback. Ria is held pending a Ria-specific authorised catalogue/playback contract.
- Disable existing provider next-episode/autoplay UI on the profile before enabling the PETFLIX service, if present; never enable two controllers. Existing Up Next add-on and multi-item playlist guards still apply. If the underlying popup setting is unknown, leave the new service disabled in that profile until audited.
- Adult default player and Helper episode order validation unchanged. Native playback mismatch notifications are unchanged. Metadata is not independent proof of content. If no valid offer exists, Ross does not show the custom next overlay.
- The false Kodi playback-failed dialog remains under investigation. Compare normal click vs context action on the same eligible, authorised episode. Do not retry if video is already active. Capture exact error timing and a redacted Kodi log excerpt if both paths produce the message; do not share stream URLs, credentials or account tokens.

## Manual acceptance (idle, from Cricky)
1. Keep last working 0.5.57~rc1 / Next Episode 0.2.6 installers. Install both candidates and restart.
2. Test Cricky before other profiles: an existing authorised episode, overlay at the existing 60/120s threshold, cancellation, natural end and next episode. Check correct Trakt profile.
3. For Ricky, Christine and Guest, enable exclusive autoplay only if their own player/order is configured and other controllers are disabled. Repeat acceptance independently. Guest can leave autoplay off.
4. Ross: first verify the native provider's competing next-episode popup is off; enable Next Episode service only in Ross's active profile. Open an authorised series episode within a populated season (not final episode), test near-end overlay, explicit Play Next at End, correct next episode and cancel. If overlay absent check PETFLIX diagnostic during playback; the service deliberately holds if metadata is incomplete or mismatch. Test Continue Watching, actual resume and Trakt account again. Compare normal click vs context action for false error. Check Companion sync separately.
5. Rollback at idle: disable Next Episode candidate first if needed, reinstall prior versions, restart; no catalogue settings changed.

70 previous regressions and 20 new synthetic tests pass; no Xbox runtime or duplicate popup acceptance performed. Ria and cross-season Ross successor are not implemented. False failure dialog is not confirmed fixed.
