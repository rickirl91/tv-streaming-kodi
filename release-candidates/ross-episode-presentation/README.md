# Ross 0.5.55~rc1 — season and episode presentation

Manual candidate from the exact published 0.5.54~rc1 ZIP. Xbox movie/TV playback and warm Home return were accepted on 0.5.54. Episode browser previously emitted bare labels and a show poster rather than native episode/season properties and still artwork.

Season items now emit season metadata, season poster (show fallback), show fanart and cached clearlogo. Episode items supply native episode media type, show title, season/episode numbers, date, synopsis, runtime when present and still/thumb/landscape (show backdrop fallback). All image paths are constrained to the existing TMDb image host. The skin remains responsible for the exact layout and image availability.

Episode artwork/plot are display-only in a bounded sidecar keyed to the exact existing identity cache. First opening a previously cached season makes one metadata refresh for its sidecar; if unavailable the old episode selection remains usable with show fallback art. Subsequent visits with the same current season cache do not refetch. The existing one-season identity cache and its expiry, catalogue eligibility checks, exact playback target, player modes, Home and wall paths are unchanged. No new provider, playback, profile or account configuration.

46 synthetic tests passed (8 new presentation cases, 32 previous playback cases, 6 previous widget cases). Older full suite was not rerun. Actual Xbox thumbnails, hero layout and navigation still require visual acceptance. No configuration change required; reinstall prior 0.5.54 if needed.
