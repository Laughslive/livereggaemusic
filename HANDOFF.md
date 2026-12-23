# Live Reggae Music — handoff notes

Background for a new Claude chat picking up this project. Read this, then `tools/update/common.md`,
`tools/update/east.md` and `tools/ADDING_A_CITY.md`.

## What the site is
- A sister site of LaughsLive (repo Laughslive/Laughslive): a "Bandsintown for Caribbean music".
  It lists reggae, dancehall, soca, calypso and African music shows within 50 miles of 48 U.S. cities
  (LaughsLive's 34 plus 14 more; the list is data/cities.json, and each city page has a short intro from data/city_intros.json).
  Venue-first and privacy-first.
- **Repo:** `livereggaemusic`, branch `main`, served by GitHub Pages.
- **Name:** The site is called "Live Reggae Music" (renamed from the placeholder "ReggaeLive" on Nov 10, 2026). The name, domain and emails live in `data/site.json`. To rename, change:
  - the logo text `Live Reggae <span class="onair">Music</span>` in index.html and in `tools/build_pages.py`;
  - `"name"` in `data/site.json`;
  - `manifest.webmanifest`;
  - the site-name strings in `install.js` and `sw.js`.
- **`index.html` is the source of truth** for all show data.

## Owner's standing rules (same as LaughsLive)
- **Privacy first.**
  - No cookies, accounts, GPS or ad trackers.
  - Never put the owner's personal email anywhere public or send it to outside services.
- **Venue / promoter first.**
  - The official seller is the link fans get.
  - Resale and listing sites are the fallback: when there's no official seller, venue or artist link, the ticket
    button goes to the resale page, labeled "Resale tickets" (owner's rule, Nov 10, 2026).
- **Accuracy:** never guess times, prices, names or URLs. Skip a show with no stated start time.
- **Genre scope** (owner's choice: "wider Caribbean", plus African music added Nov 10, 2026): reggae (incl. reggae-rock
  and Jamaican-style ska), dancehall, soca, calypso, and afrobeats/amapiano/highlife/afro-pop (type `AF`).
  Not reggaeton/Latin, dubstep or ska-punk/2-tone.
- **Secrets** go in GitHub Actions secrets, never in code. The repo may be public.
- **Before acting:** explain GitHub steps in plain words, and ask before anything irreversible.
- **Commits:** author `-c user.name="ReggaeLive" -c user.email="reggaelive@users.noreply.github.com"`,
  messages end with a `Co-Authored-By:` line.

## Differences from LaughsLive's code
- **Show types:** `RG` Reggae, `DH` Dancehall, `SC` Soca & calypso, `AF` Afrobeats & African, defined in the app script.
  - Flag `"fest"` = festival or carnival.
  - The artist search uses `?artist=` (it's `?comic=` on LaughsLive).
- **`data/site.json`:** name, domain, email addresses and the IndexNow key, all in one place.
  - Blank email addresses are left off the pages: no "Submit a show" link and no contact section until they're set.
  - The IndexNow key file `<key>.txt` sits at the repo root.
- **`tools/fetch_ticketmaster.py`:**
  - Searches each city by Ticketmaster classification name (Reggae, Dancehall, Soca, Calypso, Caribbean)
    and by keyword, within the Music segment, 90 days ahead.
  - Keeps an event only if Ticketmaster files it under one of those genres, or (for keyword hits) its own name contains a genre word.
  - Each event records `why` it was kept, and the run prints a summary for tuning.
  - **Artist watch list:** `data/watch_artists.json` (about 105 names, each with a type). Every artist is also searched
    by name U.S.-wide, so their Ticketmaster shows come in even when Ticketmaster files them under Pop or Hip-Hop
    (Tyla, for example). Names must match a listed performer or appear as whole words in the event name.
  - In total it's about 700 API calls a day, well under Ticketmaster's 5,000/day.
- **`tools/fetch_seatgeek.py`** (secret `SEATGEEK_CLIENT_ID`; skipped if unset): the same genre and watch-list searches
  on SeatGeek, saved to `data/seatgeek.json` and merged after Ticketmaster. It is for finding shows only:
  seatgeek.com links match LISTING_SITE, so fans get the venue site or a search, and resale prices are never shown.
  The merge ignores town names when matching venue names, so "Brooklyn Bowl" is never mistaken for "Brooklyn Paramount".
- **`tools/merge_ticketmaster.py`:**
  - Picks the show type from the genres and the event name.
  - Flags festivals.
  - Its `EXCLUDE` pattern drops reggaeton and non-show items (parking, upgrades…).
  - Its block-finding pattern also handles empty generated blocks; LaughsLive's version can't, but it never has empty blocks.
- **Colors:** red/gold/green on dark green. Display font: Rubik Mono One. New icons in `icons/`.
- **CNAME:** none yet. Add one with the domain when it's bought.

## Pages the build makes (tools/build_pages.py)
- Home and one page per city (title "Reggae Shows & Venues in <city>"), each with a "Reggae in <city>" intro
  (data/city_intros.json) and a list of the venues with the most upcoming shows.
- /artists/ and /artists/<name>/: tour-date pages for every watch-list artist (data/watch_artists.json) with upcoming
  shows, plus any act that headlines 3+ upcoming shows. Rebuilt from scratch each build; tribute bands are skipped.
  Each page carries schema.org MusicEvent data for Google.
  Artists with an entry in data/artist_bios.json (matched by slug) get an "About" section: original, fact-checked
  bios of about 100 words, never text copied from Wikipedia or artist sites (AdSense counts copied text as low value).
  Added Dec 22, 2026 for the 17 indexed artist pages; write one when a new artist page becomes indexable.
- /submit/ "List your event": a form that opens the visitor's email app addressed to email_shows in data/site.json
  (shows@livereggaemusic.com). No backend.
- /about/, /privacy/ from tools/pages/. Link previews use icons/og-image.png (1200×630); favicon.ico at the root.
- The listings show 50 shows at a time with a "Show more" button.
- /guides/ and /guides/<slug>/: hand-written guides in tools/pages/guides/ (2027 festival calendar; NYC, Los Angeles,
  D.C. city guides), listed in GUIDES in build_pages.py. `{{UPCOMING:NYC}}` in a guide becomes that city's next 10
  shows and `{{FESTIVALS}}` the rows flagged "fest", so guides refresh with every build. A city guide is linked from
  its city page. The festival guide says "Updated December 2026": refresh its dates when 2027 dates are announced.
- /stories/ and /stories/<slug>/: dated stories in tools/pages/stories/, listed newest first in STORIES in
  build_pages.py with a published date and a "feature until" date. Until that date a story appears in the "Latest
  stories" box on the home and city pages. `{{DAY:2026-12-31}}` in a story becomes every show on that date, grouped by
  city. Every page's header links to Stories, Guides, 2027 festivals and Tour dates.
- Thin pages: city pages with under 3 upcoming shows and artist pages with under 2 get
  `<meta name="robots" content="noindex,follow">` and are left out of the sitemap (MIN_CITY_SHOWS / MIN_ARTIST_SHOWS).
  They come back on their own as shows are added. Added Dec 2026 after AdSense said "Low value content".

## Still to do (owner)
1. **Turn on GitHub Pages:** Settings → Pages → Deploy from branch `main`, folder `/ (root)`.
   - Until a custom domain is set, the site lives at `<owner>.github.io/livereggaemusic/`.
   - At that address, links that start with `/` (icons, city pages, the app files) don't work. So judge the
     site on the real domain, or preview locally.
2. **Ticketmaster key:** Settings → Secrets and variables → Actions → New repository secret `TM_API_KEY`.
   The same key as LaughsLive is fine. Then run "Ticketmaster reggae feed" from the Actions tab once.
3. **Domain:** livereggaemusic.com (CNAME file and `data/site.json` are set). Point its DNS at GitHub Pages.
4. **Email:** done — shows@livereggaemusic.com and info@livereggaemusic.com on Proton (DNS at GoDaddy), set in `data/site.json`.
5. **Search engines and analytics:**
   - Google Search Console: put its verification tag in `tools/head_extra.html`.
   - Cloudflare Web Analytics: put its beacon in `tools/head_extra.html`. The Privacy page already describes it.
   - Bing Webmaster.
6. **Scheduled Claude updates (DONE Nov 10, 2026):** "ReggaeLive weekly update (East)" Mon 1:17 PM ET and "(West)" Mon 4:53 PM ET (twice a week until Dec 18, 2026; cut to weekly to save Claude usage); they follow `tools/update/common.md` + `east.md`/`west.md`. When adding venues or artists, also add their URLs to the task prompt (the web reader only opens URLs from search results or the prompt). Original note: create twice-weekly tasks (East and West) that follow `tools/update/east.md` and `west.md`.
   - Offset their times from the LaughsLive tasks.
   - The web reader only opens URLs found by search or listed in the task prompt, so put the confirmed venue,
     promoter and artist URLs in the prompts too.

## State at handoff (Nov 10, 2026)
- 14 hand-checked shows: UB40, The Slackers, Shaggy, Bumpin' Uglies, Holidaze (Boca Raton) and Steel Pulse NYE (Berkeley).
- Several of them link to aggregators because no official page could be opened. The ticket button then goes to the
  venue's site or a search, never the aggregator.
- Winter is the off-season. Expect most early listings to come from the Ticketmaster feed.
- Dancehall/soca parties need live checks of promoters' Eventbrite/Dice pages. Search results for them are often months old.
