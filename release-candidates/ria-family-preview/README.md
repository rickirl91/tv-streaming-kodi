# PETFLIX Ria 0.1.2 — parent-supervised catalogue candidate

A separate Ria-only add-on, using the existing family native profile and successful 0.1.13 Switch Route / 0.1.11 selector. No changes to the existing curated Ross recovery ZIP, adult add-ons, shared skin source, native locks, Power menu or Cloudflare. No Ross or adult authorizations, viewing data or playback credentials are imported.

Parent chooses from twelve fixed show suggestions, with six pre-selected: Ms. Rachel, Peppa Pig, Puffin Rock, Sarah & Duck, In the Night Garden, Twirlywoos. Other optional suggestions: Hey Duggee, Teletubbies, Pocoyo, Clangers, Bing, Bluey. These are suggestions for a parent to review, not age/episode certification. Three Home rows (Songs & learning, Gentle stories, Little adventures), no search or autoplay in the add-on. The list is local, independent, and all show tiles are non-playable. Selecting a visible title shows a text description; no adult discovery/player route is dispatched. Child can never reach parent setup through the add-on. Optional parent-only artwork lookup first extracts only exact-title/year public poster and backdrop paths from the existing Ross v4 catalogue, then fills gaps via official TMDb search using the existing local parent credential (exact unique title/year and explicit non-adult flag). No Ross permissions, history, provider data or credentials are transferred. No credential copied, persisted by Ria, logged, or requested from child. Missing posters use packaged original readable title cards, not show artwork. Hero images use the matched TMDb backdrop as fanart/landscape (no slideshow or autoplay); absent matches retain default background. The parent sees redacted lookup status and poster/hero counts. No API cost added. Artwork source TMDb; provider availability is not asserted.

## Upgrade 0.1.1 → 0.1.2

Xbox recording 19 December: nine of twelve posters rendered, with selected-show fanart transitions visible. Ms. Rachel, Teletubbies and Clangers used fallback text cards. Add six exact public image references for those three selected titles without changing the saved schema, policy, approvals, or layout. Existing exact TMDb matches take priority. Install 0.1.2 in Cricky, restart Kodi in Ria and inspect the three shows; no need to run the setup or artwork refresh again. No assets copied into the installer; the public image URLs are fixed in `reviewed_images.py`. These are reviewed source-page image references, not verified Xbox HTTP delivery; availability can change. Coverage reports count image references, not actual delivery.

Source pages for the fixed references (accessed 19 December 2026):
- Ms. Rachel (2025): [TMDb Season 1](https://www.themoviedb.org/tv/282238-ms-rachel/season/1/cast) poster; [TV Insider](https://www.tvinsider.com/show/ms-rachel/) wide series key art, from TMS.
- Teletubbies (1997): [IMDb original series](https://www.imdb.com/title/tt0142055/) poster; [GQ Japan, 25 December 2014](https://www.gqjapan.jp/culture/celebrity/20141225/teletubbies-baby-sun) landscape still predating the reboot.
- Clangers (2015): [TV Time](https://www.tvtime.com/en/show/349328) poster from TVDB; [BBC Player](https://player.bbc.com/en/brand/clangers) wide brand image.

No arbitrary image URLs accepted from saved data. No content streams, provider sessions, or playback authorization are accessed.

## Upgrade 0.1.0 → 0.1.1

Install the new ZIP in Cricky. Do not prepare Home again. Open PETFLIX Ria parent setup > Update visible shows / artwork; leave selections unchanged and accept artwork lookup and save. Restart into Ria. Existing v1 catalogue is accepted; artwork update saves a v2 catalogue with separate hero paths and preserves previous selection. Confirm the highlighted show changes the background and posters display. If missing, report poster/hero counts and fixed status (no credentials or logs).

## Xbox installation / acceptance

1. Install the manual ZIP in Cricky via the usual installation page. Keep all existing curated and switching packages.
2. Open Videos > Video add-ons > PETFLIX Ria > Open Ria parent setup (or run PETFLIX Ria from Programs if exposed). Select Prepare Ria Home. Review six pre-selected suggestions and optional additional shows. Optional artwork lookup can be skipped. Confirm explicit Ria-only stage; original profile-local navigation and skin settings are checkpointed.
3. Switch into Ria with parental supervision. Enable PETFLIX Ria, if disabled, via PIN-protected My add-ons > Video add-ons. Keep existing AF3, Skin Variables, Switch Route and Switch Selector enabled. Fully quit and reopen Kodi to permit normal generator activation. No forced generator or shared skin edit.
4. Verify Home three rows, selected titles only, poster or fallback, click a title and confirm details with playback disabled. No inherited adult rows or search. Verify Switch User, native settings, File Manager, add-on Manager PIN, adult PIN denial/cancel; test direct system navigation, Favourites, context menus and unrestricted add-ons before treating Ria as protected. Native configuration alone is not protection; keep supervised. If default AF3 surfaces still expose unrestricted navigation, do not release.
5. In Cricky run PETFLIX Ria > Update visible shows / artwork. This changes only the Ria display catalogue, not menu scope or playback approval. Restart to refresh widgets. Restore previous selection toggles to the saved previous selection.
6. Initial layout rollback: Cricky > Restore original layout, only if current staged files still match checkpoint (or before values). It refuses independent newer edits, including normal AF3 settings updates, and preserves checkpoint for parent review. Restore previous selection first if needed. No automatic overwrite of later changes.

## Verified locally
Unit tests cover fixed seeds, strict policy/route validation, exact poster matching, fallback, scoped files, checkpoint rollback, stale state, independently changed state, symlink rejection, separate child route mocks, no native playback API use and independent selection updates. Live Xbox rendering, artwork provider calls and playback not tested by this version. Ria 0.1.0 Xbox preview showed three Home rows and selection, but generic placeholder artwork. No production authorization deployed. Parent-only display controls cannot substitute for episode-level playback protection.

Source reuse: child_gate.py, child_menu.py, compat_versions.py byte-for-byte from Switch Route 0.1.13 (a3f9314487e4ec95a7dbe4a45c1b2c4ff6c0a62d2f40d062816b7cd0afdb70b6). Navigation shape adapted from exact recovery 0.5.41~rc1 (7afe8dbc8a73016c8bbb9f9b41d6e85b24f6f3b9929a50183ecf22515f7c82b4). No private local artwork or configuration included.

## Xbox acceptance checkpoint — 19 December 2026

- 0.1.0: Home rows and title navigation observed in user recording.
- 0.1.1: nine posters and selected-title hero transitions observed; three remaining fallback cards identified.
- 0.1.2: parent reports artwork is now fixed. Artwork acceptance PASS (user report); no specific image URLs or playback source audited on device.
- Native Ria profile switching was previously reported working. Protected playback remains disabled; no child playback or full security acceptance inferred.
