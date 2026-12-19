# PETFLIX: anonymous WEB resolver feasibility proof

**Do not install an older curated ZIP or enable child playback.** This proof is deliberately outside the runtime overlay; no Ross interface, watchdog, grant, production worker or adult add-on changes are made.

## Source-specific adaptation

The exact installed request_client.py source (SHA-256 pinned in the probe) includes a literal WEB client definition. The existing normal constructor chain modifies shared class variables and the base network session; simply constructing a new blank client is unsafe. The installed build_client returns `None` for anonymous _has_auth, not the existing adapter's expected `False`. The common request template also enables both content and racy checks. For this proof, parse only the known literal WEB identity and headers as data, and build one anonymous request with both content/racy confirmation flags false. The source is not executed, imported, or copied into this repository.

The probe does not instantiate the YouTube client, read adult settings, use any API key, or inherit HTTP cookies. Its independent TLS-verified standard-library transport prohibits redirects and environment proxies. It uses no login, embed workaround, alternate-client retries, signature deciphering, manifest, playlist, or playback dispatch. A successful response must contain the selected video/channel, acceptable playability, and a direct HTTPS combined MP4 format accepted by the existing verifier. A separate fresh transport must obtain the first bounded byte range of that exact source and observe an MP4 file type marker. No stream URL, response body, cookie or exception message is emitted or persisted. TLS certificate verification remains enabled.

This is a diagnostic only: a range read is not decoded playback, and absence of an explicit provider restriction is not a child safety assessment or parental grant. The 30-second monotonic limit is checked between blocking operations; each network operation also has an 8-second socket timeout (not a hard whole-operation deadline). A provider might decline this ordinary anonymous WEB request or provide only adaptive/ciphered streams. That is a substantive feasibility result; do not silently loosen the checks.

## Run locally

Run from the candidate directory:

    python3 proof/test_isolated_web_probe.py

Then use the exact installed source with either `--addon-root /path/to/plugin.video.youtube` or `--backup /path/to/backup.zip`. The latter reads only one source member, never extracts the backup or reads settings. Use a parent-selected, known public video with independently known channel ID:

    python3 proof/isolated_web_probe.py --backup "/path/to/backup.zip" --video VIDEO_ID --channel CHANNEL_ID

The command returns nonzero for **every** result except `VERIFIED_MEDIA_RANGE`. For a negative control repeat with an intentionally mismatched channel ID of valid shape. Expect `IDENTITY_MISMATCH` when the provider supplies the actual identity; never a successful range. A provider rejection may independently prevent testing that control.

Outcome examples:

- `SOURCE_MISMATCH`: installed source differs; stop, don't remove pin.
- `PROVIDER_HTTP_403`, `PROVIDER_DENIED_OR_UNAVAILABLE`, `PROVIDER_RESTRICTED`: provider refusal; no alternate client or stream request.
- `PROVIDER_BOT_CHECK`, `PROVIDER_LOGIN_REQUIRED`, `PROVIDER_AGE_OR_CONTENT_CHECK`, `PROVIDER_REGION_RESTRICTED`, `PROVIDER_CLIENT_UNSUPPORTED`, `PROVIDER_UNPLAYABLE`, `PROVIDER_ERROR`, `PROVIDER_LIVE_OFFLINE`: allowlisted refusal classes. Text matches (when present) are advisory; raw status, reason and response bodies are never printed. Never circumvent a provider refusal.
- `IDENTITY_MISMATCH`: no media request.
- `NO_VERIFIED_PROGRESSIVE_STREAM`: no acceptable direct MP4 in this response; no fallback.
- `MEDIA_HTTP_403`, `MEDIA_RANGE_UNAVAILABLE`: verified identity but media access failed.
- `VERIFIED_MEDIA_RANGE`: exact-identity response and bounded progressive media read; not Xbox acceptance, no authorization and no playback.

Keep real provider requests local/supervised, not in GitHub CI. CI uses synthetic media responses, source fixtures and transport tests only. Do not copy raw video response JSON or signed URLs into issues, chats or logs.

## Inactive runtime hardening

The service controller now requires an explicit cheap readiness predicate, schema-v3 reader and counted AV-start callbacks. It clears stale mailbox entries upon handoff, rechecks source immediately after dispatch, rejects multiple start events, cancels stale preparation generations (including observed Ross→adult→Ross transitions), and limits stalled renewal workers to one per session controller. The base local media watchdog retains a Boolean consume_start interface. No startup or grant activation is enabled. The native event and profile-switch behavior must still be verified on Xbox; a profile roundtrip not observed by the service cannot be inferred. Offline CI checks do not publish or upload an obsolete installer.

## Separate ordinary TV-client feasibility diagnostic

The supervised WEB experiment returned PROVIDER_UNPLAYABLE on 19 December.
WEB in the recovered request client is a miscellaneous API template, not one
of the installed player's initial playback group. The recovered player
source identifies that group as tv_unplugged and tv. The separate
isolated_tv_probe.py reads the fingerprinted literal ordinary tv template
and also verifies the player source and group; no installed add-on source
is executed or imported. Both source files are read privately and directly
from the backup. The client identity and device fields are exactly those of
the existing add-on template, not invented or adjusted in response to a
refusal. It uses no authentication, API key, cookies, alternate client,
embed context, signature deciphering or content-confirmation flags.

This is NOT a fallback for the refused WEB sample. The diagnostic is
deliberately restricted to a different known public Creative Commons
sample, Blender's Big Buck Bunny (YE7VzlLtp-4, UCSMOQeBJ2RAnuFungnQOxLg).
The prior refused video is rejected locally; arbitrary test video IDs are
not accepted. An Xbox or Ross runtime is not being activated. A provider
denial terminates the experiment with no media request. Even if the
response verifies video/channel, adaptive, ciphered and manifest/SABR
responses are classified only, not followed.

    python3 proof/test_isolated_tv_probe.py
    python3 proof/isolated_tv_probe.py --backup "/path/to/backup.zip"

The latter performs at most one precisely scoped player request, then only
if the strict checks pass, a small media range read. Outcomes beginning
PROVIDER_OK_ mean that identity and playability validation succeeded but
there was no acceptable direct progressive stream. They do not prove
usable media, authorization, age suitability or decoded playback. The
test outcome VERIFIED_MEDIA_RANGE still requires supervised device
playback and current parental authorization before release.


## Supervised live result — stop anonymous resolver exploration

19 December 2026: the iMac ran both pinned diagnostics using the recorded Xbox backup. WEB returned `PROVIDER_UNPLAYABLE` (commit f677257ed837b442995897d26c6db8c68ffcef7b); the separate ordinary TV template returned `PROVIDER_BOT_CHECK` (commit 7c3622ba57c260e8217ee62875af9ca2e095a1bf). Neither supplied verified playable media or established live playback provenance. Offline regressions passed, but they are not device acceptance. The bot check is a provider authentication/integrity requirement; stop anonymous client experiments and do not bypass it. A supported sign-in/player route with independent child safeguards must be evaluated before any protected playback activation. The official YouTube child's profile with parent code is a temporary separate-app option, not PETFLIX whitelist synchronization. No production service, grant flag, adult credentials, or live recovery installer has been altered.
