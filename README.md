# repository.seren-scrapers
Seren scrapers - a4kscrapers_easynews_orion

## Install

These are Seren *provider packages* (`a4kScrapers`, EasyNews/`a4kNewsgroups`, Orion) — not Kodi add-ons. They never appear in Kodi's Add-ons browser. Seren installs and updates them entirely on its own, through its own provider-manager screen. Seren itself must already be installed first.

1. In Seren: **Tools → Provider Tools → Manage Provider Packages → Install Package**.
2. Choose **Web Location...** — this opens Seren's "Enter Zip URL" prompt.
3. Paste one of the URLs below, confirm, then repeat steps 1-3 for each remaining package.

| Package | URL |
|---|---|
| a4kScrapers | `https://raw.githubusercontent.com/minhgi/repository.seren-scrapers/main/repo/zips/a4kScrapers/a4kScrapers-2.99.196.zip` |
| EasyNews (a4kNewsgroups) | `https://raw.githubusercontent.com/minhgi/repository.seren-scrapers/main/repo/zips/a4kNewsgroups/a4kNewsgroups-1.4.17.zip` |
| Orion | `https://raw.githubusercontent.com/minhgi/repository.seren-scrapers/main/repo/zips/Orion/Orion-5.0.1.zip` |

a4kScrapers 2.99.196 lets the AIOStreams (personal manifest) scraper use the TMDB season and episode numbers when a show has no IMDb id and the add-on that asks sends them (Prism does; Seren does not yet, so nothing changes for Seren today).

a4kScrapers 2.99.195 makes the Stremio-style scrapers (Torrentio, Comet, MediaFusion, Meteor, AIOStreams) and DMM ask for every different season and episode number of an episode at the same time instead of one after the other, and a release that comes back more than once from one scraper is now listed once.

a4kScrapers 2.99.194 gives the TheRARBG scraper a second address, torrentgalaxy.one (it returns the same results), which it tries when therarbg.to does not answer.

a4kScrapers 2.99.192 and 2.99.193 take four changes from the Prism build of a4kScrapers: the Stremio-style scrapers (Torrentio, Comet, MediaFusion, Meteor) no longer send a second search when the alternative season and episode are the same as the main ones; the AIOStreams scraper asks its Comet, MediaFusion and Meteor fall-backs at the same time instead of one after the other; a connection that cannot be made now fails after 4 seconds; and the stored Cloudflare cookies are saved in a form Seren can write to its cache (no scraper reached that code before, so nothing visible changes).

a4kScrapers 2.99.189 to 2.99.191 send fewer requests to the sites: Nyaa three searches per episode, Torlock at most three at one a second, 1337x one every two seconds (stopping when refused), Kickass2 at most five per run, and no more unlimited retries when a site answers with error 500.

a4kScrapers 2.99.188 removes the TorrentDownload and TorrentProject2 scrapers: TorrentDownload now answers searches with a Cloudflare check, and TorrentProject2's sites redirect elsewhere or do not answer.

a4kScrapers 2.99.187 fixes the Tokyo Toshokan scraper stopping early on its RSS fallback: a search with no results there was taken for a site failure, so the remaining searches were skipped.

a4kScrapers 2.99.186 adds a Tokyo Toshokan scraper (anime only). It searches tokyotosho.se, falls back to tokyo-tosho.net, and then to the tokyotosho.info RSS feed, which gives no seeder counts. Seren 3.9.327 or later runs it in the anime tier.

a4kScrapers 2.99.185 makes the nyaa.si scraper fall back automatically to a mirror (nyaa-si.translate.goog) when nyaa.si itself cannot be reached, for example when a router or network filter blocks the secure connection to nyaa.si. A mirror that worked is remembered for 6 hours, then nyaa.si is tried first again.

a4kScrapers 2.99.184 fixes the Knaben scraper crashing with an AttributeError when its first request failed (it now returns nothing, like any other failed lookup), and restores the folder entries inside the zip that the 2.99.183 zip was missing, which made Seren's automatic update to 2.99.183 fail with a KeyError for meta.json. It also contains everything in 2.99.183.

a4kScrapers 2.99.183 rebuilds the nyaa.si scraper to follow its published robots.txt: requests are now spaced 5 seconds apart (nyaa's own Crawl-delay) instead of 1, across Kodi instances too, with fewer total requests per lookup and a hard cap so a slow or blocked nyaa.si costs one request, not a full budget.

a4kScrapers 2.99.182 renames the TorrentGalaxy provider to TheRARBG (its old address torrentgalaxy.one no longer exists, so it already ran on therarbg.to), drops domains that no longer exist, and makes EZTV, YTS, TorZ, Zilean, Kickass2, TorrentProject2 and AnimeTosho try their fastest domain first. Use it with Seren 3.9.317 or newer so TheRARBG keeps its Tier 6 place.

a4kScrapers 2.99.176 stops the torz, torrentsdb and eztv scrapers from failing on a title that has no IMDb id (they now return nothing for it), and lets the Zilean scraper reach its server without the site-check that was landing on a login page, so it returns results again.

a4kScrapers 2.99.173 recognises season packs more accurately and reports the size of the episode file, including sizes in TB, in its Stremio-style scrapers. It needs Seren 3.9.309 or newer.

a4kScrapers 2.99.165 hides the DMM (Debrid Media Manager) scraper: debridmediamanager.com now refuses requests from tools and its torrent API needs a paid sponsor key. The scraper file stays in the package and can be listed again if DMM reopens.

4. **EasyNews needs credentials before it'll return anything.** Back in Manage Provider Packages, select `a4kNewsgroups` → **Configure Package** → enter your EasyNews username/password. Orion and a4kScrapers don't need this step.

Once installed, Seren checks each package's `remote_meta` on its own maintenance cycle and re-downloads automatically when a version goes up — no need to repeat these steps for future updates.
