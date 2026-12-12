# Automatic Catalogue 0.1.1~rc1 — offline contract review

**Guest stability HOLD. Manual review candidate prepared, not published to Pages or deployed.**

Compared the exact published Automatic Catalogue 0.1.0 ZIP (SHA-256 9ea8af7527edc1813ae043762b27716c35ef011f49bdc55b0b326cb64e08705d) and Dynamic Catalogue 0.1.6 ZIP (ccd1d6f75567e4380a090d454cba2dfd48030e3c42b5c36b694ce88b337fdf9f). All four runtime files are byte-identical to the review branch at 275601ab797e0193843594d3808a1680dea2db0e. No runtime source change was needed in this follow-up. The verified Dynamic Catalogue default.py, multi.py, quality.py and own_tmdb.py hashes match the scheduler's dependency gates. The public endpoint, parameter, no-redirect and per-call budget logic, consent, native profile check, idle checks, snapshot and transaction handling are preserved. Context/bridge compatibility and Kodi APIs remain mocked in the offline contract tests; the live guard is unchanged, not accepted on Xbox.

## Reproduce

From this directory, with the original published dependency ZIP at repository root:
```sh
python3 -m unittest -q test_autorefresh_shutdown.py test_autorefresh_contract.py
python3 build_review.py /path/to/new/script.tvstreaming.autorefresh-0.1.1~rc1.zip
```

If the dependency ZIP is stored separately, set PF_DISCOVERY_ZIP to its exact local path. Tests reject a changed ZIP or module hash. All 15 focused tests passed locally (original 5 plus 10 new); Python 3.13, mocked Kodi, actual discovery modules and temporary SQLite fixtures, no real account credential or external request. The simulated stalled body uses a real local socket pair with a shortened read timeout, not an actual 2s Xbox transport measurement. The inherited test file emits two unclosed fixture database ResourceWarnings under Python 3.13; no test failed. This is not a full repository regression run.

New tests cover typed body and wrapped open timeouts, preserved titles/snapshot/cursors, 90s scheduling and resumed successful work, successful page insertion with adult exclusion, abort after response, absent consent, profile and master-path exclusion, consent withdrawn before transport, HTTP 401/403/429/503 pause, quota cap, unchanged nonautomatic timeout/endpoint policy, and declined enable confirmation. The timed-out request retains its quota reservation and job cursor; selection may rotate to another pending job at the next eligible tick rather than immediately reattempting that same job.

The adapter reduces urllib's automatic socket timeout from 15s to 2s. This is a per-blocking-operation/inactivity bound where the platform honors it, not an absolute end-to-end deadline. DNS, progressive response reads, Kodi API calls, SQLite locks, classification and transactions are not given a two-second total deadline. It does not interrupt an in-flight call or guarantee return before Kodi's five-second deadline. The discovery Client still uses 15s on the manual path.

The deterministic build uses four exact runtime files only, fixed timestamps, sorted paths and ZIP_STORED. Python compile, manifest identity, ZIP CRC, file readback and repeat build equality passed. ZIP SHA-256: 307ef53be0db4345d1a67884f89e875f4898028aaff82695b4df9b1c9988b9c6 (13,669 bytes). Original 0.1.0 remains the rollback ZIP on the existing installation source; no index or checksum change has been made to main. No additional services or auto-update behavior changes.

## Deployment gate

Do not deploy until the operator is ready and the current affected-file checkpoint and scheduler-state rollback are verified. Preserve the existing discovery database, saved consent, counters and cursors. Once authorised, publish the exact ZIP as a manual review release and independently verify the live Pages download and original rollback. With operator supervision, confirm a successful idle automatic page refresh before one marked native Cricky-to-Guest comparison with LAN watch and PIN entered on Xbox. Restore the prior debug setting if pending. Record PIN submission, usable Guest Home, deadlines, service restart and recovery. No repeat freeze tests without supervision. The candidate addresses only one observed first-party shutdown contributor; the exact blocked phase, other service deadlines, Guest freeze, playback, Trakt isolation and parental acceptance remain unresolved. No changes were made to the Xbox or iMac in this offline follow-up.
