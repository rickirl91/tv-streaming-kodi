# Ross 0.5.52~rc1 — supervised playback monitoring

Manual test only. Baseline is the exact published 0.5.51~rc1 ZIP. The catalogue wall fix is retained byte-for-byte; only the add-on version and daily catalogue playback module change.

Existing parent enablement remains strict by default. From parent setup, choose Enable / disable Ross movie and TV playback > Supervised monitoring test and confirm the warning. Strict playback checks and disabling the feature remain available in the same menu.

For the parent-supervised monitoring mode, an exact eligible movie or episode must still be selected through the existing guarded catalogue, and the same parent-context/profile checks, metadata lookup, provider dispatch and player readiness checks apply. No provider settings, source selection, access controls, or credentials change. During the initial playback sequence, an absent video flag is diagnostic rather than an immediate stop, within the existing start timeout. Once video starts, a missing or mismatched reported identity generates a fixed warning and requires parent verification rather than stopping the selected video. A successful player report is not independent proof of content; incorrectly labelled media could play. This is not a recommendation for unattended use. Monitor warnings contain no URLs or credentials.

The parent selection and current context, one session and one video start, playlist boundary, existing secure transport validation, initial start deadline and session lifetime remain enforced. The general watchdog remains intact for unrelated playback, the supervised legacy pilot, local media and YouTube. No adult profile change.

Build: python3 build.py (requires 0.5.51~rc1 ZIP at repo root). Test: python3 -m unittest -v test_monitor. 17 synthetic cases passed; previous build's 62 tests were not rerun. Actual Xbox playback remains unverified. Rollback: choose Strict playback checks, or reinstall previous ZIP and re-enable strict mode through parent setup if required.
