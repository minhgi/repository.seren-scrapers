# Changelog

a4kScrapers 2.99.200 to 2.99.203 and a4kNewsgroups 2.0.4 to 2.0.6 (EasyNews) improve anime results. Nyaa, AnimeTosho, SubsPlease, TsukiHime and TokyoToshokan search a show by its Japanese title (looked up on AniList with the show id that Seren Nixgate supplies). EasyNews also finds later seasons named "Title S2 - 05" or "2nd Season - 05". Releases of another season, of spin-offs, of films and of the wrong episode of a long-running show are no longer listed, and "S01E1150" style releases are read (with Seren 4.0.9 or later). Film-length episodes can list "Movie 05" style releases (with Seren 4.0.10), and TsukiHime reads "Season 1-6" packs.

a4kNewsgroups 2.0.2 and 2.0.3 (EasyNews): an anime episode is now also searched by its Japanese title and overall episode number (for example "Sousou no Frieren 05"), the usual fansub naming; the title is looked up on AniList with the show id that Seren Nixgate's anime search supplies. Files of a later season such as "One Punch Man 3 - 05" or "... 2nd Season - 05" are no longer taken for season 1, and a show with no year in Seren's data now gets results.

a4kScrapers 2.99.197 to 2.99.199 fix reported sizes and two site faults. Sizes written as GiB or MiB (AnimeTosho) are now read, as are Meteor's "29 seeders" seeder counts. MediaFusion gives the size of the whole torrent for a season or batch pack: such a pack is now marked as a pack when Seren can read its name, so the size is worked out per episode, and otherwise the average size per episode is shown. A site mirror that cannot be reached is now passed over for the next one (a slow one is still used), and nyaa.si titles no longer show `&#39;` or `&amp;`, which could drop a film with an apostrophe in its name.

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
