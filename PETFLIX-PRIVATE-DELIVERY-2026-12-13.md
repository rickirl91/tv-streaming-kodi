# PETFLIX private delivery and combined trace · 13 December 2026

**Combined Xbox deployment remains HOLD.** The private SMB share exists and eight files are checksum-verified on the Mac. Native Kodi SMB authentication and package access are not verified yet. Keep Guest unchanged until delivery, current fingerprints, a fresh checkpoint and supported rollback all pass.

## Delivery and private staging

- Revalidated the existing iMac and Xbox LAN addresses. TCP 445 on the Mac accepted a connection. Mac share inspection confirmed KodiBackups has guest access disabled and retains its dedicated account ACL, and the folder and ZIPs inherit its intended permissions. No shares, ACLs, account settings or passwords were changed.
- All eight ZIPs matched the existing manifest in the private review folder, transfer folder and staged KodiBackups subfolder. All eight reviewed archives passed CRC. Trace/rollback comparisons found only the five expected instrumented provider files.
- Kodi authenticated over its existing LAN endpoint. Cricky was active and no players were active. The initial source list had no KodiBackups path, and the direct directory query returned Kodi RPC error -32602. This does not establish an SMB-authentication failure because the source has not been configured or verified in the native UI. Use Kodi's documented SMB **Add network location** flow and enter SMB credentials privately on the device. Confirm eight filenames and read access without installing. Share access has no bearing on the runtime rollback gate. [Kodi SMB setup](https://kodi.wiki/view/SMB)
- No private ZIP, file hash manifest or backup data has been uploaded to GitHub. The public commit records only the findings.

## Live version drift and provider rollback

Authenticated live RPC and the most recent private export agree that TMDb Helper is **6.22.9**. The previously reviewed private pair is 6.22.8, so it must not be installed. The current snapshot is the 13 December 10:52 export with 35,024 files, one issue and unverified full-device restore. Its archive SHA-256 matched the receiver receipt. The complete reviewed non-bytecode rollback files for TMDb Movies, YouTube and Embuary each matched that snapshot. Kodi's add-on registry passed SQLite quick-check.

| Add-on | Current version | Registry origin | Exact native rollback consideration |
| --- | --- | --- | --- |
| TMDb Helper | 6.22.9 | repository.jurialmunkey | Registry lists 6.22.9. Its official ZIP differs from the private baseline in two bundled databases. Both databases passed integrity and had identical SQL dumps. Exact source-only trace and exact rollback packages are staged separately for private review, not approved for a live trial. |
| TMDb Movies | 1.1.382 | repository.angelitto | Registry records update rule 2 and lists 1.1.383 in the original repository. The exact local rollback is available but a repository-origin-preserving route to 1.1.382 is unverified. Do not select 1.1.383 or edit the registry. |
| YouTube | 7.4.4rw+unofficial.4 | repository.redwizard | Registry lists the same version from Red Wizard. Exact official ZIP content and the full native restore cycle still need validation. Preserve the existing YouTube restrictions and settings. |
| Embuary Helper | 2.0.8 | repository.xbmc.org | Prior same-version install, startup/navigation, live trace and official rollback passed. Current export again matches the known original package. |

No update-rule rows were recorded for the other three. A native **Versions** entry from the original repository is distinct from a local cached ZIP route. Confirm the exact original repository package and its restoration semantics on Xbox before proceeding. No live registry writes, origin edits, automatic update changes, source patching or downgrades. [Kodi native version selection](https://github.com/xbmc/xbmc/blob/master/xbmc/addons/gui/GUIDialogAddonInfo.cpp)

## TMDb Helper differences

The old 6.22.8 rollback was compared with the official distribution independently verified against the pinned Git object. The three pre-existing differences were:

- `resources/databases/awards.db` and `resources/databases/collections.db`. Both versions passed SQLite integrity and produced identical SQL dumps. Preserve the private checkpoint bytes for exact offline recovery.
- `resources/tmdbhelper/lib/api/request.py`. The 6.22.8 private baseline includes the existing PETFLIX abort-aware request guard. It is absent from both the newer Xbox 6.22.9 export and the current official 6.22.9 package. No source was changed to add or remove it in this session.

The current 6.22.9 service entry matched the known trace anchor byte for byte. A private exact-6.22.9 pair was rebuilt from the 10:52 checkpoint. Both packages contain the same 703 non-bytecode files except for the single verified trace entry in the instrumented variant. ZIP CRC, SHA-256, source compilation and exact member comparison passed. The pair is not staged in the eight-package folder and was not deployed. It retains the current 6.22.9 state. Porting the historical 6.22.8 guard requires separate compatibility review and is not part of this package.

## Continuation

1. Confirm real authenticated SMB enumeration and access through Kodi. If native SMB is unavailable, prefer the existing paired encrypted transport with an explicitly scoped package receiver over an anonymous network listener. Keep delivery local.
2. Resolve a supported origin-preserving rollback for TMDb Movies 1.1.382 and verify the Red Wizard and Jurialmunkey rollback packages. Recheck all current versions, registry settings and the watchdog after any provider changes. Take a new verified affected-file checkpoint immediately before any live deployment.
3. Only if all gates pass, use the native package workflow for the combined reviewed originals and trace variants. Verify startup, settings, fingerprints and accepted playback/navigation before one supervised native Guest comparison with LAN watch. Keep Automatic Catalogue 0.1.1~rc1 and all other safety settings. Abort on any regression and restore through the verified route.
4. Continue operation-level phase attribution when the deployment is ready. This session did not modify any provider, run a new Guest attempt or infer shutdown fixes from package checks.

## Additional exact rollback evidence

The 10:52 export contains exact cached originals for TMDb Movies 1.1.382 and YouTube 7.4.4rw+unofficial.4. The YouTube cache name contains a space in place of its plus sign. Its internal manifest still declares the exact installed version. Both cached ZIPs passed CRC and every member byte matched the reviewed rollback packages. The two exact cached ZIPs were preserved privately. No corresponding package rows are recorded for these add-ons in the exported registry, so a Kodi cached-version picker entry is not verified. Native local ZIP installation is distinct from restoring the original repository origin.

Angelitto's official index currently contains 1.1.383 in its all-platform feed. The Red Wizard endpoint responded on the Mac but did not serve a parseable index or ZIP during this check. That does not negate the exact version listed in the exported Kodi registry, and it does not verify a usable native repository reinstall. The exact byte rollback and the repository-origin gate are both necessary for the combined deployment.
