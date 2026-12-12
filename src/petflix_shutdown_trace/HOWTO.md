# PETFLIX Shutdown Trace 0.1.2

Review candidate. Fits only the five verified fingerprints from the live Xbox archive of 12 December. The guard checks idle Cricky, native locks and the existing AF3 skin. It does not modify credentials, profiles, add-on enablement, caches, databases, playback, parental controls or the installation index. The only modified live files are the five verified Python sources.

## Apply and observe once

1. Install the review ZIP from the existing rickirl91 GitHub Kodi source in Cricky. Open PETFLIX Shutdown Trace and select **Inspect fingerprints and rollback**. Require five verified original files. Select **Apply temporary shutdown trace**. Require five instrumented files and retain the generated checkpoint. Do not retry on HOLD.
2. Fully quit and reopen Kodi into Cricky once to load the new sources. Check Cricky Home and open **PETFLIX Shutdown Trace → Mark next native Guest attempt**.
3. Start the LAN watch without switching profiles yet. From the maintenance checkout, run `./tools/PETFLIX.command watch --seconds 360 --interval 3`. Enter the Kodi HTTP password only in the masked Terminal prompt. Wait for **Watch active**.
4. Choose Guest once using native Kodi Profiles. Enter the existing PIN directly on the Xbox. Record when the PIN was submitted and when Guest Home became usable, or record the last screen if it stalls. Do not repeat the attempt. If stalled, wait up to 90 seconds to observe progress, then quit Kodi and reopen Cricky once. Inspect **previous-session trace** before another restart. If Guest succeeds, stop the watch and preserve the session log. Return to Cricky only after the outcome is recorded and inspect **current-session trace**. Share only the categorized screen or private redacted report.
5. The report shows whether a monitored phase began and returned, explicit invoker deadlines, and network/service events where Kodi logged them. It does not expose raw log text or credential values. A pending phase is a lead. For a service that returned before its invoker timed out, investigate dependent workers before proposing cancellation.

## Rollback

In idle Cricky, select **Restore original source files**. The installer checks the on-device checkpoint and all five current hashes before writing. It reads back restored files and reports five originals. Restart Kodi once in Cricky for service code to reload. If a replacement fails during apply or restore, in-process rollback restores the pre-operation bytes where the hashes still match. If it reports incomplete rollback or an interrupted-operation lock, preserve the displayed state and the checkpoint and stop. A single supported reinstall of each original provider may be a separate recovery path only after checking the exact version and all pre-existing patches. Never reset Kodi to recover this diagnostic.

The archived original source is held privately. Only the renderer and expected fingerprints are distributed. Thirteen local tests against copies from the actual backup passed. Apply, restore, switch timing and confirmed root cause still require Xbox validation. No add-on is disabled and no Python thread is force-stopped by this diagnostic.
