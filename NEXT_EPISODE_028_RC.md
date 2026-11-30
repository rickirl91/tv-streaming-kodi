# Next Episode 0.2.8 RC

This Xbox candidate extends the installed 0.2.5 service to isolated Guest, Ricky and Christine profiles. It reuses the existing overlay, manual selection, cancellation, natural completion, season-transition and Still Watching logic. Each additional adult profile has its own opt-in, off by default. Cricky continues using its original opt-in and playback route.

The pilot checks the active profile and database paths, the configured TMDb Helper player and the absence of competing autoplay. Kodi children’s profiles and Diag fall outside the service’s recognised profiles. Guest keeps native TMDb Helper Continue Watching and Trakt. This candidate contains only the Next Episode update.

## Verification

- 20 local Next Episode tests passed across the resolver, controller and service suites.
- The ZIP passed integrity checks. Its checksum is recorded in the download index.
- Xbox overlay, playback and profile-switch acceptance remain pending. Start with authorised Guest playback once a current private checkpoint and component rollback have been verified.

## Install and roll back

1. Verify the current private checkpoint, the previous 0.2.5 installer and how to restore the prior add-on files and settings if Kodi rejects an older ZIP. Keep the existing Cricky settings.
2. Install the 0.2.8 RC in Kodi. In Guest, open TV Streaming Next Episode settings and enable **Enable Next Episode in this adult profile**. Keep the provider’s own Next Episode options off. Confirm the service settings and active profile before starting playback.
3. Test manual Next Episode, cancelling, natural completion, a season transition and Still Watching. Return to Cricky and check that its own Next Episode setting and navigation agree with the baseline.
4. For immediate Guest rollback, turn off its new setting. For component rollback, restore 0.2.5 and its prior settings through the verified component checkpoint. Full Kodi disaster recovery on retail Xbox remains unverified.
