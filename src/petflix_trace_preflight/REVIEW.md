# Shutdown trace checkpoint-only preflight

Guest stability remains HOLD. Latest supervised attempt after Automatic Catalogue 0.1.1~rc1: the operator confirmed a freeze, no LAN report. On-console review reported 78 ms between Automatic Catalogue abort and the next service event, compared with the earlier explicit 5.015 s deadline interval. This is one observed comparison, not proof all its workers drained or a causal network timing measurement. TMDb Movies, YouTube and Embuary Helper again reported deadlines, and one timeout remains unattributed. Retain the RC; its successful live discovery test expanded raw records from 193 to 254. Playback/navigation and broader profile acceptance remain open.

## Why this preflight

Trace 0.1.2 previously failed creating its transaction lock at the existing long checkpoint location, before any service writes. Do not retry that location or remove the old lock. The already deployed Backup 0.1.10 code uses a short workspace under translated Kodi special://home/ for isolated restore rehearsal. This suggests a separate short workspace may be a supported option, but does not prove that the new location is writable.

This standalone executable uses only special://home/pftrace/ as its fixed private checkpoint workspace. It verifies all five current installed originals against the fingerprints from the reviewed trace renderer before any workspace write. It requires the established idle Cricky/master path, AF3 and native locks, rejects master mode, checks fixed path components for links, uses a new directory and exclusive lock, rehearses flush, replacement, readback and cleanup on a dummy file, saves five originals under flat names o0 through o4 and verifies the manifest and saved bytes against the current sources. It never writes under installed add-ons, touches the old trace workspace, stops services, or modifies credentials, settings, databases, accounts or caches. No background service or network endpoint. It never overwrites an existing workspace. On error preserve it and do not retry. The lock remains after an interrupted transaction where created; no access-control changes or lock bypass.

## Local validation

Ten tests passed using synthetic source fixtures in a temporary local filesystem, including valid prepare/readback, existing checkpoint refusal, mismatch before writes, permission failures, interrupted lock, tampered original and receipt, linked path, profile guard and external source change. Python compile, manifest and ZIP CRC/readback passed. Actual five installed fingerprints are not independently reverified in this ChatGPT session; they are pinned to the prior exact review and checked on device by the executable.

Manual ZIP: script.tvstreaming.tracepreflight-0.1.0.zip, 3821 bytes, SHA-256 74c65e8e4ec072dede2fe138cc9b926e67a6062b9d2d53938c9d1895e68450f3.

From this directory run python3 -m unittest -v test_checkpoint.py. No private source bytes committed. Package contains addon.xml, checkpoint.py and default.py only.

## Operator instructions

Install only the manual preflight in idle Cricky with debug logging off. Choose Prepare isolated checkpoint (no service changes), confirm once, and share the fixed report. Do not switch profiles or restart for the purpose of this preflight. If it passes, keep the workspace untouched; a later normal restart and read-only Verify existing checkpoint can establish persistence. If HOLD, stop, preserve workspace and report. This does not certify permission to write or roll back live provider source files. A separate reviewed installer and explicit supervised acceptance are required before applying trace markers, and all prior locks/checkpoints must be respected. The current trace 0.1.2 and backup remain unchanged. No speculative runtime fix for third-party services. The blocker is attribution of the actual blocking phase and a verified supported deployment/rollback route.