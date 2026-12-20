# Ross 0.5.54~rc1 — warm Home return and quiet playback end

Manual candidate from the exact published 0.5.53~rc1 ZIP. The Xbox report confirmed playback works and Home briefly shows No Results before refilling. The existing read-only directory guard rejects every request during playback, explaining a plausible empty refresh when the skin reloads during playback transitions. Live timing has not yet been measured.

Only canonical Home/hero widget requests may refresh while Kodi is playing. The existing profile, matching database, registry, recovery journal, current catalogue validation, eligibility and row restrictions continue to apply. Search, wall, episode, parent setup, YouTube and playback actions retain their original idle guard. Each widget builds off-screen and rechecks the context before one batch publication; the validated snapshot is not redundantly validated by the non-search row selector. Kodi disk list caching stays disabled so profile/catalogue revocations cannot reuse a stale listing. Existing local catalogue/artwork caches are used unchanged. No new cache or network access is added.

In normal player mode, PLAYER_ITEM_UNAVAILABLE is still recorded but does not produce a child-facing notification. A reported metadata mismatch still produces the parent warning. Playback enforcement/modes, adult profiles, poster wall and other add-ons are unchanged.

32 previous playback tests and six new synthetic widget tests passed, including profile-change-before-publication rejection and the post-playback diagnostic behavior. Earlier 62-test suite not rerun. Actual Xbox return timing and skin refresh behavior remain unverified. Install manually and test a warm return after stopping a movie; no settings changes are required.
