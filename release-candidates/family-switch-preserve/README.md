# PETFLIX family switching 0.1.11 — preserve existing child menus

Ricky decided not to replace the Power menu with the 0.1.10 minimal menu; retain the current layout and require native master PIN protection for settings/admin functions. Xbox 0.1.9 refused unknown saved row format; the precise live rows are not yet observed.

Reviewed source:
- Skin Variables 2.3.21 commit 160cfd3021b36d950e54c59c3a65e9172948147a node/tree.py stores guid-XXXXXXXX, submenu and widgets; template/iteration.py expands item keys; exact reviewed 2.3.20–22 generator scope remains in compat_versions.
- AF3 3.7.3 commit cdac3a643e013c51e4f6bb4fbc6fd79fd59a8201 Power templates compare item_disabled to True, use native onclick path only when target empty. Six exact installed static template hashes required.
- Kodi 21.2-Omega input/WindowTranslator.cpp and guilib/WindowIDs.h identify native Settings, Add-on Browser, Files and Programs window aliases/numeric IDs; GUIPassword.cpp checks the associated native locks. No claim that every possible context menu or other route is protected.

New candidate:
- Recognises reviewed metadata incl. valid GUIDs and empty nested nodes; exact native Settings, Add-ons, File Manager, Programs and power actions remain untouched. Unknown fields/routes, nonempty targets/nested nodes, ambiguous disabled format or duplicate Switch User refuse writes and child entry. Favourites/unrestricted routes are not assumed safe.
- Patch only the unique existing reviewed Switch User path. No removal, no replacement, no implicit create. Refuse on different live state. Original bytes and rebuild marker backed up, verified rollback; separate child menu and native security gates remain.
- Report fixed per-row categories and reasons, not raw private paths, labels, IDs, field names or values. Installed native template source verification added. Existing 0.1.6 native selector rollback and native 0.1.7 XML unchanged.
- No changes to native profile locks, catalogue, Cloudflare configuration, adult menus or playback.

Installation: From Cricky, install selector 0.1.11 then route 0.1.11. Open Compatibility and native security report first; if actual Ross rows are reviewed, select Repair existing child Switch User shortcut only. If any row is unreviewed, send fixed diagnostic report; do not reset. Separately test native Settings PIN cancel and successful parent entry from Ross, exit master mode. Programs and media info editing still require review; all child security criteria remain required before supervised native switching. Apply native selector window only when ready; restart and inspect actual generated route. Ria separate later. Existing checkpoints remain compatible. Exact rollback refuses independent changes; backup retained.
