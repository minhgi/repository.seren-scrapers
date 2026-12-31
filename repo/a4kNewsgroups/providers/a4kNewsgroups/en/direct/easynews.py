# -*- coding: utf-8 -*-
from base64 import b64encode
import re
import requests
import time
import unicodedata
from urllib.parse import quote

import xbmcgui

from resources.lib.common.source_utils import (
    clean_title,
    get_info,
    get_quality,
    de_string_size,
    remove_from_title,
    remove_country,
)
from resources.lib.modules.exceptions import PreemptiveCancellation
from resources.lib.modules.globals import g

from providerModules.a4kNewsgroups import common

_exclusions = ["soundtrack", "gesproken", "sample", "trailer", "extras only", " ost"]
_resolutions = [
    "2160p",
    "216op",
    "4k",
    "1080p",
    "1o8op",
    "108op",
    "1o80p",
    "720p",
    "72op",
    "480p",
    "48op",
]

# CJK character ranges — EasyNews Solr doesn't index CJK well; skip CJK-heavy aliases
_CJK_RE = re.compile(r"[　-鿿豈-﫿가-힯]")

# Maximum alias queries added per search (keeps wall-clock time bounded)
_MAX_ALIAS_QUERIES = 3

# After this many seconds into a search, extra queries (bare E-number, aliases) are skipped once
# the first query has produced results. Keeps Easynews inside Seren's pre-scrape / early-tier window.
_EXTRA_QUERY_BUDGET = 8.0
# (connect, read) timeout in seconds for one search request
_REQUEST_TIMEOUT = (5, 15)
# Seren's alias list holds an anime's romaji (Japanese) title among every other language, so it is asked for by id
_ANILIST_URL = "https://graphql.anilist.co"
_ANILIST_QUERY = "query($id:Int){Media(id:$id,type:ANIME){title{romaji english} episodes}}"
_ANILIST_TIMEOUT = 3
_SEASON_SUFFIX_RE = re.compile(r"(?:\s+(?:\d+(?:st|nd|rd|th)\s+season|(?:season|part|cour)\s+\d+|(?:the\s+)?final\s+season))+\s*$", re.I)
# Titles that name a later season. A trailing 2-9 / II-IV only counts when the title without it is also known,
# so a show whose own name ends in a number keeps its aliases.
_LATER_SEASON_WORDS_RE = re.compile(r"\s(?:[2-9](?:nd|rd|th)\s+season|(?:season|part|cour)\s+[2-9]|final\s+season)$")
_LATER_SEASON_NUMBER_RE = re.compile(r"\s(?:[2-9]|ii|iii|iv)$")
# A second cour of one season ("Part 2", "2nd Cour"): its count restarts, so no season pair is guessed for it
_LATER_PART_RE = re.compile(r"\b(?:part|cour)\s+(?:[2-9]|ii|iii)\b|\b[2-9](?:nd|rd|th)\s+(?:part|cour)\b")
# What fansubs put between the title and the episode: "S2 - 05", "Season 2 - 05", "2nd Season - 05", "II - 05", "2 - 05"
_SEASON_MARK = r"(?:s0?([2-9])|season\s?0?([2-9])|([2-9])(?:nd|rd|th)\s+season|(ii|iii|iv)|([2-9]))"
_ROMAN = {"ii": 2, "iii": 3, "iv": 4}
_TECH_TAG_RE = re.compile(r"(?<!\d)(?:8|10)[ ._-]?bits?\b|(?<![\d.])(?:2\.0|5\.1|7\.1)(?!\d)", re.I)


class sources:
    def __init__(self):
        self.language = ["en"]
        self.base_link = "https://members.easynews.com"
        self.search_link = "/2.0/search/solr-search/advanced"
        self.query_link = f"{self.base_link}{self.search_link}"
        self.auth = self._get_auth()
        self.start_time = 0
        self._is_episode = False
        self.sort_params = {
            "s1": "relevance",
            "s1d": "-",
            "s2": "dsize",
            "s2d": "-",
            "s3": "dtime",
            "s3d": "-",
        }
        self.search_params = {
            "st": "adv",
            "sb": 1,          # Solr search backend (required for phrase matching)
            "fex": "m4v,3gp,mov,divx,xvid,wmv,avi,mpg,mpeg,mp4,mkv,avc,flv,webm",
            "fty[]": "VIDEO",
            "spamf": 1,       # Spam filter: drop posts crossposted >100 times
            "u": "1",         # Remove duplicate results
            "gx": 1,
            "pno": 1,         # Page number
            "sS": 3,
            "pby": 1000,      # Results per page (was 350)
            "safeO": 0,
        }
        self.search_params.update(self.sort_params)

    def _get_auth(self):
        auth = None
        try:
            username = common.get_setting("easynews.username")
            password = common.get_setting("easynews.password")
            if username == "" or password == "":
                return auth
            user_info = f"{username}:{password}"
            user_info = user_info.encode("utf-8")
            auth = f"Basic {b64encode(user_info).decode('utf-8')}"
        except Exception as e:
            common.log(f"a4kNewsgroups.easynews: could not authorize - {e}", "error")
        return {"Authorization": auth}

    def _return_results(self, source_type, sources, preemptive=False):
        if preemptive:
            common.log(
                f"a4kNewsgroups.{source_type}.easynews: cancellation requested",
                "info",
            )
        elif preemptive is None:
            common.log(
                f"a4kNewsgroups.{source_type}.easynews: not authorized",
                "info",
            )

        common.log(f"a4kNewsgroups.{source_type}.easynews: {len(sources)}", "info")
        common.log(
            f"a4kNewsgroups.{source_type}.easynews: took {int((time.time() - self.start_time) * 1000)} ms",
            "info",
        )
        return sources

    def _make_query(self, query):
        query = "".join(
            [c for c in unicodedata.normalize("NFKD", query) if unicodedata.category(c) != "Mn"]
        )

        params = dict(self.search_params)
        params["gps"] = query
        results = requests.get(
            self.query_link,
            params=params,
            headers=self.auth,
            timeout=_REQUEST_TIMEOUT,
        ).json()

        down_url = results.get("downURL")
        dl_farm = results.get("dlFarm")
        dl_port = results.get("dlPort")
        files = results.get("data", [])

        return down_url, dl_farm, dl_port, files

    def _process_item(self, item, down_url, dl_farm, dl_port, simple_info):
        post_hash, size, post_title, ext, duration = (
            item["0"],
            item["4"],
            item["10"],
            item["11"],
            item.get("14", ""),
        )

        if item.get("virus"):
            return
        if item.get("type", "").upper() != "VIDEO":
            return
        # Duration filter: skip clips shorter than ~5 minutes (trailers, samples)
        if re.match(r"^\d+s", duration) or re.match(r"^[0-5]m", duration):
            return

        cleaned = clean_title(post_title)

        if not self.title_check(post_title, simple_info):
            return
        if self._check_exclusions(cleaned):
            return
        if not self._check_languages(item.get("alangs", []), item.get("slangs", [])):
            return

        stream_url = down_url + quote(f"/{dl_farm}/{dl_port}/{post_hash}{ext}/{post_title}{ext}")
        file_dl = f"{stream_url}|Authorization={quote(self.auth['Authorization'])}"
        if g.get_bool_setting("scraping.easynews.noseek", False):
            file_dl += "&seekable=0"

        # Title is authoritative; fullres ("1920 x 1080") or width fills in when title
        # has no resolution token. fullres tried first — it is non-zero more often than
        # the integer width field on posts that lack explicit resolution in the title.
        quality = get_quality(post_title)
        if quality == "SD":
            fullres = item.get("fullres", "") or ""
            m_res = re.match(r"(\d+)\s*[xX]\s*(\d+)", fullres)
            width = int(m_res.group(1)) if m_res else int(item.get("width", 0) or 0)
            if width > 1920:
                quality = "4K"
            elif width > 1280:
                quality = "1080p"
            elif width > 720:
                quality = "720p"
            # else: keep "SD" — width ≤ 720 or unknown confirms SD

        source = {
            "scraper": "easynews",
            "release_title": post_title,
            "info": get_info(post_title),
            "size": de_string_size(size),
            "quality": quality,
            "url": file_dl,
            "debrid_provider": "Usenet",
            "headers": self.auth,
            "filetype": ext,
        }
        if self._is_episode:
            # An episode file is a single episode, not a pack. Without this Seren ranks it below every
            # season pack (package sort key 0) and treats it as an unknown package type.
            source["package"] = "single"
        return source

    def _run_queries(self, queries, simple_info, results, always=1):
        """Run queries sequentially, appending deduplicated sources to the caller's `results` list.

        Appending into the caller's list means a cancelled scrape (PreemptiveCancellation) still returns
        every source collected before the cancellation."""
        seen_urls = {r["url"] for r in results}

        sent = []
        for index, q in enumerate(queries):
            if index >= always and results and time.time() - self.start_time > _EXTRA_QUERY_BUDGET:
                common.log(
                    f"a4kNewsgroups.easynews: budget reached, skipped {len(queries) - index} extra queries",
                    "info",
                )
                break
            try:
                # A callable builds its search only when reached; "" means there is nothing new to ask
                if callable(q):
                    q = q()
                if not q or q.lower() in sent:
                    continue
                sent.append(q.lower())
                down_url, dl_farm, dl_port, files = self._make_query(q)
                for item in files:
                    source = self._process_item(item, down_url, dl_farm, dl_port, simple_info)
                    if source is not None and source["url"] not in seen_urls:
                        seen_urls.add(source["url"])
                        results.append(source)
            except PreemptiveCancellation:
                raise
            except Exception as e:
                common.log(f"a4kNewsgroups.easynews: query failed: {e}", "warning")

        return results

    @staticmethod
    def _number(value):
        try:
            return int(value)
        except (TypeError, ValueError):
            return 0

    @staticmethod
    def _running_episode(simple_info):
        """The episode number of an anime numbered straight through all its seasons ("One Piece" S22E1150), else 0."""
        episode = sources._number(simple_info.get("episode_number"))
        running = sources._number(simple_info.get("absolute_number")) or episode
        return episode if simple_info.get("isanime") and 99 < episode == running < 1900 else 0

    @staticmethod
    def _fansub_pair(simple_info, info=None):
        """(season, episode) as fansubs number a later season of an anime, or None when there is none to search.

        Trakt often files every season under season 1; Seren then gives the pair as alternative_season/episode.
        None keeps the ordinary behaviour."""
        if not simple_info.get("isanime"):
            return None
        number = sources._number
        trakt = (info or {}).get("info") or {}  # Trakt's numbers; simple_info's may have been replaced by the pair
        season = number(trakt.get("season")) or number(simple_info.get("season_number"))
        episode = number(trakt.get("episode")) or number(simple_info.get("episode_number"))
        alt_season = number(simple_info.get("alternative_season"))
        alt_episode = number(simple_info.get("alternative_episode"))
        # Trakt already files this as a later season: a guess that replaced it is not to be trusted
        if season >= 2 and episode and number(simple_info.get("season_number")) != season:
            return season, episode
        if alt_season >= 2 and alt_episode and alt_season != season:
            # A second cour filed under one season is not a second season
            if season == 1 and number(simple_info.get("no_seasons")) >= 2:
                return None
            if number(simple_info.get("thetvdb_part")) >= 2:
                return None
            if any(_LATER_PART_RE.search(clean_title(a)) for a in simple_info.get("show_aliases", []) if a):
                return None
            return alt_season, alt_episode
        if season >= 2 and episode:
            return season, episode
        return None

    @staticmethod
    def _season_marked(post_title, split, titles_cleaned, simple_info):
        """True / False for a name that states its season before the episode ("Title S2 - 05"), else None."""
        pair = simple_info.get("fansub_pair")
        if not pair or re.search(r"s\d+ ?e\d+|season ?\d+ ?(?:episode|ep) ?\d+", split, re.I):
            return None
        bases = set(titles_cleaned) | {_LATER_SEASON_WORDS_RE.sub("", t) for t in titles_cleaned}
        bases = sorted((t for t in bases if len(t) >= 3), key=len, reverse=True)
        if not bases:
            return None
        match = re.search(
            rf"(?:^|\s)({'|'.join(map(re.escape, bases))})\s+{_SEASON_MARK}\s+"
            rf"(?:e(?:p(?:isode)?)?\s*)?(\d{{1,3}})(?:v\d)?(?:\s|$)",
            split,
            re.I,
        )
        if not match:
            return None
        base, lead = match.group(1), split[: match.start(1)].strip()
        if lead and not sources._bracket_prefixed(post_title, f"{lead} {base}", base):
            return None
        short, word, ordinal, roman, bare, episode = match.groups()[1:]
        season = int(short or word or ordinal or bare) if not roman else _ROMAN[roman.lower()]
        episode = int(episode)
        # "2nd Season - 29" is the running count; a small number is the episode inside that season, and where
        # Trakt splits the seasons itself so is any number the season is long enough to hold
        trakt_season = sources._number(simple_info.get("trakt_season") or simple_info.get("season_number"))
        # A number the season cannot hold is the running count. Its length: Trakt's where Trakt splits the seasons,
        # else the later AniList entry's, else no season is assumed to be longer than 26
        if trakt_season >= 2:
            length = sources._number(simple_info.get("no_episodes"))
        else:
            length = sources._number(simple_info.get("entry_length")) or 26
        running = 0 < length < episode and episode == sources._number(simple_info.get("absolute_number"))
        if season != pair[0] or not (episode == pair[1] or running):
            return False
        return not sources._not_this_episode(post_title, episode)

    @staticmethod
    def _named_entry(post_title, split, simple_info):
        """True for the episode written under the later entry's own name: "Title The Final Season - 05"."""
        names = simple_info.get("entry_names")
        episode = sources._number(simple_info.get("alternative_episode"))
        if not names or not episode:
            return False

        def plain(text):
            return re.sub(r"\bthe (?=final season\b)", "", text)

        text = plain(split)
        for name in sorted({plain(n) for n in names}, key=len, reverse=True):
            match = re.search(
                rf"(?:^|\s){re.escape(name)}\s+(?:e(?:p(?:isode)?)?\s*)?(\d{{1,3}})(?:v\d)?(?:\s|$)", text, re.I
            )
            if not match or int(match.group(1)) != episode:
                continue
            lead = text[: match.start()].strip()
            if lead and not sources._bracket_prefixed(post_title, f"{lead} {name}", name):
                continue
            return not sources._not_this_episode(post_title, episode)
        return False

    @staticmethod
    def _not_this_episode(post_title, episode):
        """True when the number read as the episode is a recap "05.5", the start of a batch "05 - 12",
        or only a technical tag ("10 bit", "5.1"). Cleaning splits all of these into separate numbers."""
        # The episode has to be there once the bit depth and audio channels are taken out
        if not re.search(rf"(?<!\d)0*{episode}(?!\d)", _TECH_TAG_RE.sub(" ", post_title)):
            return True
        number = rf"(?<!\d)(?<!\d{{4}}-)0*{episode}"  # not the month of a date
        batch_end = r"(?=\s*(?:$|[\[\(]|\.mkv|\.mp4|complete\b|batch\b|end\b|fin\b|\d{3,4}p))"
        patterns = [
            rf"{number}\.5(?!\d)",
            rf"{number}(?:-|~)\d{{1,3}}(?![\dp])",
            rf"{number}(?:v\d)?(?:\s*(?:-|~|\+|&|_)\s*|\s+to\s+)\d{{1,3}}(?!\d){batch_end}",
        ]
        return any(re.search(pattern, post_title, re.I) for pattern in patterns)

    @staticmethod
    def _romaji_title(anilist_id, known=(), entry=None):
        """The show's romaji title as fansubs write it; "" when it cannot be had.
        `entry`, when given, also receives AniList's full titles and episode count."""
        if not anilist_id:
            return ""
        try:
            response = requests.post(
                _ANILIST_URL,
                json={"query": _ANILIST_QUERY, "variables": {"id": int(anilist_id)}},
                timeout=_ANILIST_TIMEOUT,
            )
            media = response.json()["data"]["Media"]
            romaji = media["title"]["romaji"] or ""
            if entry is not None:
                entry.update(romaji=romaji, english=media["title"].get("english"), episodes=media.get("episodes"))
        except PreemptiveCancellation:
            raise
        except Exception as e:
            common.log(f"a4kNewsgroups.easynews: no romaji title: {e}", "warning")
            return ""
        title = clean_title(_SEASON_SUFFIX_RE.sub("", romaji.replace("\u00d7", " x ")))
        # "... II" / "... 2" is dropped only when Seren also knows the title without it
        number = _LATER_SEASON_NUMBER_RE.search(title)
        if number and title[: number.start()] in known:
            title = title[: number.start()]
        return title

    @staticmethod
    def _alias_queries(primary_title, aliases, suffix):
        """Build up to _MAX_ALIAS_QUERIES additional search strings from the alias list.

        Filters CJK-heavy strings (EasyNews Solr won't index them meaningfully) and
        deduplicates against the primary title."""
        seen = {primary_title.lower()}
        extra = []
        for alias in aliases:
            if not alias:
                continue
            if len(_CJK_RE.findall(alias)) > len(alias) * 0.4:
                continue
            a = clean_title(alias)
            if not a or a.lower() in seen or len(a) < 3:
                continue
            seen.add(a.lower())
            extra.append(f'{a} {suffix}')
            if len(extra) >= _MAX_ALIAS_QUERIES:
                break
        return extra

    def episode(self, simple_info, info, **kwargs):
        self.start_time = time.time()
        self._is_episode = True
        sources = []
        if not self.auth:
            return self._return_results("episode", sources, preemptive=None)

        show_title = clean_title(simple_info["show_title"])
        season_xx = simple_info["season_number"].zfill(2)
        episode_xx = simple_info["episode_number"].zfill(2)
        absolute_number = simple_info.get("absolute_number", "")
        is_anime = simple_info["isanime"]
        aliases = simple_info.get("show_aliases", [])

        season_ep = f"S{season_xx}E{episode_xx}"
        queries = [f'{show_title} {season_ep}']

        pair = self._fansub_pair(simple_info, info)
        trakt_season = ((info or {}).get("info") or {}).get("season")
        simple_info = dict(simple_info, fansub_pair=pair, trakt_season=trakt_season)
        anilist_id = simple_info.get("anilist_id")
        known = {clean_title(a) for a in [show_title, *aliases] if a}
        looked_up = []

        # A later entry Seren confirmed: the id is that entry's own, so its full name and length can be used
        later_entry = self._number(simple_info.get("alternative_season")) >= 2 and (
            self._number(simple_info.get("season_number")) == self._number(trakt_season)
        )

        def romaji():
            if not looked_up:
                entry = {}
                looked_up.append(self._romaji_title(anilist_id, known, entry))
                if later_entry:
                    # A sequel told apart only by a symbol ("Title!!", "Title?") cleans to the first season's name
                    full = [t.replace("\u00d7", " x ").replace("\u2019", "'") for t in (entry.get("romaji"), entry.get("english")) if t]
                    names = set()
                    if not any(re.search(r"[!?*+]|[^\x00-\x7f\u2013\u2014]|[^\w\s)\]]\s*$", t) for t in full):
                        names = {clean_title(t) for t in full}
                    simple_info["entry_names"] = sorted(n for n in names if len(n) >= 3 and n != show_title)
                    simple_info["entry_length"] = entry.get("episodes") or 0
            return looked_up[0]

        alias_suffix = season_ep
        if pair:
            number_xx = str(pair[1]).zfill(2)
            alias_suffix = f"S{str(pair[0]).zfill(2)}E{number_xx}"
            if alias_suffix != season_ep:
                queries.append(f"{show_title} {alias_suffix}")
            ordinal = {2: "2nd", 3: "3rd"}.get(pair[0], f"{pair[0]}th")

        # Absolute-number fallback for anime
        # (previously dead code — return was inside the for loop so this never ran)
        if is_anime and absolute_number:
            queries.append(f'{show_title} {absolute_number}')
            if str(absolute_number).isdigit():
                queries.append(lambda: f"{romaji()} {str(absolute_number).zfill(2)}" if romaji() else "")

        if season_xx != "01" and self._running_episode(simple_info):
            queries.append(f"{show_title} S01E{episode_xx}")

        # The fansub forms of a later season come after the running count, so a slow day still finds what it did before
        if pair:
            queries.append(lambda: f"{romaji() or show_title} S{pair[0]} {number_xx}")
            queries.append(lambda: f"{romaji() or show_title} {ordinal} season {number_xx}")
            queries.append(lambda: f"{romaji() or show_title} {number_xx}")

        # Bare E{xx} query: K-drama files often use "Show E01" without a season prefix.
        # Only for non-anime season-1 (bare E files have no season context).
        if not is_anime and season_xx == "01":
            queries.append(f'{show_title} E{episode_xx}')

        # Alias queries: enriched by Seren's AniList/MAL/Asian-drama title expansion
        queries.extend(self._alias_queries(show_title, aliases, alias_suffix))

        try:
            # A later season has two numberings to ask for, each by show title and by number
            self._run_queries(queries, simple_info, sources, 4 if pair else 1)
        except PreemptiveCancellation:
            return self._return_results("episode", sources, preemptive=True)

        return self._return_results("episode", sources)

    def movie(self, title, year, imdb, simple_info=None, info=None, **kwargs):
        self.start_time = time.time()
        self._is_episode = False
        sources = []
        if not self.auth:
            return self._return_results("movie", sources, preemptive=None)

        _si = simple_info or {}
        title = clean_title(_si.get("title") or title)
        year = str(_si.get("year") or year)
        aliases = _si.get("aliases", [])

        queries = [f'{title} {year}']
        queries.extend(self._alias_queries(title, aliases, year))

        try:
            self._run_queries(queries, _si, sources)
            if not sources:
                # Last-resort: title only, no year (original fallback behaviour); errors are caught like any query
                self._run_queries([title], _si, sources)
        except PreemptiveCancellation:
            return self._return_results("movie", sources, preemptive=True)

        return self._return_results("movie", sources)

    @staticmethod
    def _bracket_prefixed(post_title, cleaned_title_part, title):
        """True when the text before the show title is only a leading [group] / (tag) block of the raw post title.

        "[ZECHS] Show" cleans to "zechs show"; "Real PD Kansas City" cleans to "real pd kansas city" and must not
        be accepted for the alias "Kansas City" just because it ends with it.
        """
        if not cleaned_title_part.endswith(" " + title):
            return False
        prefix = cleaned_title_part[: -(len(title) + 1)].strip()
        lead = re.match(r"^\s*(?:[\[(][^\])]*[\])][\s._-]*)+", post_title or "")
        return bool(lead) and bool(prefix) and clean_title(lead.group(0)) == prefix

    @staticmethod
    def _later_season_title(title, titles):
        if _LATER_SEASON_WORDS_RE.search(title):
            return True
        number = _LATER_SEASON_NUMBER_RE.search(title)
        return bool(number) and title[: number.start()] in titles

    @staticmethod
    def title_check(post_title, simple_info):
        meta_title = simple_info.get("title") or simple_info.get("show_title") or ""
        aliases = simple_info.get("aliases") or simple_info.get("show_aliases") or []
        post_cleaned = clean_title(post_title)
        if "show_title" in simple_info:
            country = simple_info.get("country", "")
            year = simple_info.get("year", "")
            post_cleaned = remove_country(post_cleaned, country)
            post_cleaned = remove_from_title(post_cleaned, year)
        meta_cleaned = clean_title(meta_title)
        # Drop empty cleaned titles: CJK/Thai/Korean aliases clean to "" (clean_title strips
        # non-ASCII), and "" == the empty show-name part of a nameless release such as
        # "S01E07 Awkward Phase", which let any S01E07 file through for Asian dramas.
        titles_cleaned = [
            t for t in (meta_cleaned, *[clean_title(alias) for alias in aliases]) if t
        ]
        episode_regex = r"(.*)((?:s(\d+) ?e(\d+))|(?:season ?(\d+) ?(?:episode|ep) ?(\d+))|(?: (\d+) ?x ?(\d+)))(.*)"

        # An empty year must not be used as a pattern: it would cut every name down to nothing
        year_text = str(simple_info.get("year") or "")
        split = re.split(re.escape(year_text), post_cleaned, 1, re.I)[0] if year_text else post_cleaned
        split = re.split(
            rf"{'|'.join(_resolutions)}",
            split,
            1,
            re.I,
        )[0]
        split = split.rstrip()

        if "show_title" in simple_info:
            # "1150.5" is a recap special, however the name goes on to state it
            running = sources._running_episode(simple_info)
            if running and re.search(r"(?<!\d)%d(?![ .]5 ?[gmtGMT][iI]?[bB](?![a-zA-Z]))(?:\.5(?!\.?\d)|[ .]5(?=[ .\-]+[a-zA-Z]))" % running, post_title):
                return False
            verdict = sources._season_marked(post_title, split, titles_cleaned, simple_info)
            if verdict is not None:
                return verdict
            if sources._named_entry(post_title, split, simple_info):
                return True

            data = re.search(episode_regex, split)

            if data is None:
                # A bare number carries no season, so for season 1 a later season's title ("... 2nd Season - 05")
                # must not count. The show's own title always does; an entry Seren mapped later is left alone.
                bare_titles = titles_cleaned
                if str(simple_info.get("season_number")) == "1" and not simple_info.get("alternative_season"):
                    bare_titles = [
                        t for t in titles_cleaned if t == meta_cleaned or not sources._later_season_title(t, titles_cleaned)
                    ]

                # Bare-episode fallback: handles EP NN, E NN, and romanized "Title NN"
                # patterns that have no season prefix and don't match episode_regex.
                ep_bare = None

                # Pattern A: explicit ep/e prefix ("EP 08", "EP08", "E01", "E 01")
                m = re.search(r'(.*?)\sep\s*(\d+)(?:\s|$)', split, re.I)
                if m is None:
                    m = re.search(r'(.*?)\se\s*(\d+)(?:\s|$)', split, re.I)
                if m:
                    show_title_bare = m.group(1).rstrip()
                    ep_bare = int(m.group(2))
                    if not any(
                        show_title_bare == t or (t and sources._bracket_prefixed(post_title, show_title_bare, t))
                        for t in bare_titles
                    ):
                        return False
                else:
                    # Pattern B: romanized/alias title anchors the bare number
                    # e.g. "[RH] Danshi Koukousei no Nichijou - 01 [hash]" →
                    # clean → "rh danshi koukousei no nichijou 01 hash"
                    matched = False
                    # Four digits only for a running count: elsewhere they are a year
                    digits = 4 if sources._running_episode(simple_info) else 3
                    for t in bare_titles:
                        if not t or len(t) < 5:
                            continue
                        # "Title 2 - 05" is season 2 episode 5, not episode 2: a lone 2-9 with another number
                        # right after it names the sequel
                        m2 = re.search(
                            rf'(?:^|\s){re.escape(t)}\s+(?![2-9]\s+\d{{1,3}}(?:v\d)?(?:\s|$))(\d{{1,{digits}}})(?:\s|$)',
                            split, re.I
                        )
                        if m2:
                            ep_bare = int(m2.group(1))
                            matched = True
                            break
                    if not matched:
                        return False

                # Season gate: bare episodes carry no season context.
                # Accept only when: season==1 and ep matches, OR absolute_number matches.
                ep_expected = int(simple_info["episode_number"])
                abs_num     = int(simple_info.get("absolute_number") or 0)
                season      = int(simple_info["season_number"])
                if not ((season == 1 and ep_bare == ep_expected) or
                        (abs_num > 0 and ep_bare == abs_num)):
                    return False
                return True

            data = data.groups()

            show_title = (data[0] or "").rstrip()

            # endswith fix: handles group-prefixed titles like "[ZECHS] Show" →
            # "zechs show", where show_title.endswith(" show") identifies the show.
            if not any(
                show_title == t or (t and sources._bracket_prefixed(post_title, show_title, t))
                for t in titles_cleaned
            ):
                return False

            numbers = []
            for pos in [(2, 3), (4, 5), (6, 7)]:
                if not any([None in (data[pos[0]], data[pos[1]])]):
                    numbers.append((int(data[pos[0]]), int(data[pos[1]])))
            wanted = [(int(simple_info["season_number"]), int(simple_info["episode_number"]))]
            if simple_info.get("fansub_pair"):
                wanted.append(tuple(simple_info["fansub_pair"]))
            running = sources._running_episode(simple_info)
            if running:
                wanted.append((1, running))
            if numbers and not any(i in wanted for i in numbers):
                return False
            return True
        elif any([split == title for title in titles_cleaned]):
            return True

        return False

    @staticmethod
    def _check_exclusions(clean_title):
        return any([i in clean_title for i in _exclusions])

    @staticmethod
    def _check_languages(alangs, slangs):
        english_audio = alangs is None or "eng" in alangs
        english_subtitles = slangs is None or "eng" in slangs
        return english_audio or english_subtitles

    @staticmethod
    def get_listitem(return_data):
        list_item = xbmcgui.ListItem(path=return_data["url"], offscreen=True)
        list_item.setContentLookup(False)
        list_item.setProperty("isFolder", "false")
        list_item.setProperty("isPlayable", "true")

        return list_item
