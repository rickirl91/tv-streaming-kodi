# PETFLIX Xbox maintenance

## Run the read-only toolkit

Use macOS Terminal, Python 3.10 or later, and the same trusted LAN as the Xbox. Keep Kodi HTTP authentication on and use the existing private address. Download or clone this checkout and run these commands from its root.

```sh
./tools/PETFLIX.command
./tools/PETFLIX.command snapshot
./tools/PETFLIX.command watch --seconds 360 --interval 3
```

The launcher asks for the **Kodi HTTP password** using masked input. Use `--mac-dialog` to open a masked macOS dialog. The password stays in process memory until exit. No password flags, credential files or PIN entry through the utility. Kodi's HTTP Basic authentication is suitable here only on the trusted home LAN. Never expose the endpoint through port forwarding, tunnels or untrusted Wi-Fi. The address and port can be supplied with `--address` and `--port` if the trusted LAN endpoint changes. Each run creates a private JSONL report in `~/Library/Application Support/PETFLIX/Audit`. Use `--output` to save elsewhere privately.

The inventory includes installed versions, enabled flags, dependencies and the service query reported by Kodi. A service declaration is not evidence that the worker ran. The active profile, window ID, available memory and CPU labels, TMDb Helper monitor flags and connection interruptions are sampled separately. A `--container 501` option can be repeated for widget IDs verified in the particular hub XML. Boolean activity indicates loading only for those containers. It does not measure total Kodi work or certify that poster art finished drawing.

Only fixed Kodi RPC methods and the exact two Kodi session logs are accepted. The tool requests logs before and after the watch, when available. It keeps only event categories, timestamps, pseudonymous **logging** threads and known add-on IDs. The thread number in the JSON is local to that log and does not identify a Python invoker. Raw text, source URLs, media titles, PINs and account data are excluded. Review results before sharing. Upload only the redacted report to ChatGPT, keeping private backups, raw Kodi logs and account material local.


Each run prints the absolute report path before authentication, writes and synchronizes every redacted JSONL record as it arrives, and labels live provenance, request start, loss, recovery and stop reason. Use ordinary ASCII double hyphens in Terminal, for example `--seconds 360 --interval 3`. Leave Terminal open until **Watch active** before touching the Xbox. Ctrl-C records the operator stop and preserves all completed observations, including a failed authentication or connection sample. For an interrupted watch, use the on-console log inspector instead of relying on post-watch fetches. The latest missing watch report cannot be reconstructed from console screenshots.

## Capture the Guest failure

1. Start from idle Cricky Home, stop any playback or active library scan, and leave the installed patches, refresh settings and caches as they are. Run the watch command. Wait for **Watch active**.
2. First use the **native Kodi profile manager** to select Guest. Cancel its PIN dialog once. Record the time the prompt opened and closed. Cricky should remain active. Then start a second native attempt and enter the correct Guest PIN **on the Xbox**. Record times for PIN submission, the first usable Guest Home and any apparent freeze. Avoid repeated rejection attempts. If settings expose a retry limit, check it before any deliberate rejection case.
3. If Guest succeeds, use a normal native return to Cricky and time it. If the screen stalls, note whether the PIN closed and the GUI still responds. Wait up to 90 seconds from PIN submission for this experiment. Stop the watch with Ctrl-C to attempt the last log read. If Kodi must be relaunched to recover, preserve the previous Kodi session log before restarting again. The existing Guest Diagnostic 0.1.1 can inspect the marked previous-session log locally if the LAN endpoint refuses log download.
4. Compare the report with the two human timestamps and the diagnostics. In upstream Kodi the PIN gate must succeed before the load is queued. On handling that load, Kodi stops add-on services before bringing down network services, then saves/unloads settings and recreates the texture/database state. A LAN drop can therefore be expected during successful switching. When Kodi never leaves the old profile or never drops LAN, the last reachable sample alone cannot prove whether the native load started. Compare the failed trace with a successful transition and the previous-session log. Managed Switch's acknowledgement establishes the helper monitor cleared its flags. It cannot certify that unrelated or helper-owned worker threads drained. [Kodi PIN handling](https://github.com/xbmc/xbmc/blob/master/xbmc/interfaces/builtins/ProfileBuiltins.cpp), [Kodi native profile lifecycle](https://github.com/xbmc/xbmc/blob/master/xbmc/profiles/ProfileManager.cpp).

Start with Cricky → Guest and the return. After reliable reproduction, compare a second adult source and an ordinary adult destination under the same conditions. Later supervised acceptance covers all six profiles, cold login, cancel and rejection, normal Home navigation, approved movie/episode playback and resume, profile-specific Trakt records, and child restrictions. A name change in the report is only one part of acceptance. Never play disallowed content in a child profile or submit PINs through an RPC call.

For performance, time selection to the first interactive row and to the fully populated first viewport, then test See All. Run three first visits after confirmed Kodi restarts and three return visits in-session per hub. Keep network, profile, content and navigation path fixed. Report median and range, and keep PIN entry time separate from switch time. The previous Reality TV documentation estimates about 24 s before optimisation, 14 s in the earlier trial, 10 s for the newer cold baseline and 1 s warm. Use these as historical observations until measured with identical endpoints. Keep eight preview titles plus See All where eligible, full walls and the existing progressive generator.

## Read the private backup or an existing local log

```sh
./tools/PETFLIX.command backup "/path/to/private/candidate.zip" --check-databases
./tools/PETFLIX.command log "/path/to/kodi.old.log" --backup "/path/to/private/candidate.zip"
```

Backup mode reads the archive's profile registry, counts profile config/data and artwork files, inventories add-on manifests, and optionally runs SQLite integrity checks on closed copies in private temporary storage. Files with a companion journal or WAL are counted separately and held. The original archive is untouched. Historical backup inventory and SQLite results cannot establish current Xbox configuration or locking. The tool does not inspect account settings, measure cache hit rate or read Xbox processes directly.

For secure export, reuse the existing on-console TV Streaming Backup utility and trusted paired receiver. Before any future Xbox change, take a fresh affected-file checkpoint and verify the corresponding restore path. Use the existing utility for an isolated verify/extract where appropriate. Full disaster recovery and raw filesystem access on retail Xbox remain unverified. Never commit a backup, unredacted log or diagnostic report containing personal data.

## Continue development from GitHub

Keep source changes on a separate branch. Add direct evidence and exact versions before proposing a worker cancellation or skin change. Compare normal switch with no playback, with recently used widgets and after idle refresh. If a repeatable service timeout precedes native shutdown, identify its entry point, individual worker and blocking call before modifying scheduling. Recheck that cooperative shutdown leaves database writes intact and that the service starts once on the new profile. Retain the current generator and auto-refresh checkpoints. See `PETFLIX-SKIN-MAINTENANCE.md` for the upstream baseline and isolation rules. Do not use Managed Switch 0.1.0 as an accepted baseline.

```sh
python3 -m unittest discover -s tests -p test_petflix_audit.py
```

## Optional on-console diagnostic candidate

Kodi returned HTTP 401 for both session log downloads while authenticated ordinary RPC calls succeeded. If this persists, the shipped Guest Diagnostic 0.1.1 remains a useful first fallback. It runs only when opened and keeps the raw log local. When the report cannot distinguish invokers, build the narrow 0.1.2 candidate locally with `python3 tools/build-petflix-guest-diagnostic.py /path/to/private/output`. It recognizes Kodi's real “script didn't stop” line, groups explicit invoker IDs separately from logging threads, and can save the categorized report under its profile-specific data directory for retrieval in an existing private backup. The candidate is offline-validated and still needs Xbox acceptance. It creates no listener, scheduled work or background service. Leave 0.1.1 installed until the updated utility's affected files are checkpointed and rollback is verified. For the one-shot candidate, retain the previous ZIP and export any useful report before restoring the previous installer.
