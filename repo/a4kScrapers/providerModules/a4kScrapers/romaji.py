# -*- coding: utf-8 -*-
"""The Japanese (romaji) title of an anime, the name fansub releases carry.

Seren's alias list holds it among every other language, so picking the first
alias that looks different often picks a translation nobody uses on a release.
AniList is asked once per show, by the id Seren passes."""

import json
import re
import threading
import time

import requests

from .source_utils import clean_title, running_episode, tools
from .utils import database

_URL = 'https://graphql.anilist.co'
_QUERY = 'query($id:Int){Media(id:$id,type:ANIME){title{romaji english}}}'
_TIMEOUT = 3
_RETRY_AFTER = 60
_SEASON_SUFFIX_RE = re.compile(
    r'(?:\s+(?:\d+(?:st|nd|rd|th)\s+season|(?:season|part|cour)\s+\d+|(?:the\s+)?final\s+season))+\s*$')
_NUMBER_SUFFIX_RE = re.compile(r'\s(?:[2-9]|ii|iii|iv)$')

_lock = threading.Lock()
_titles = {}
_failed = {}


def _log(message):
    try:
        tools.log(message, 'notice')
    except Exception:
        pass


def _titles_for(anilist_id):
    """(romaji, english) from AniList, or None when it cannot be had now."""
    with _lock:
        if anilist_id in _titles:
            return _titles[anilist_id]
        if time.time() - _failed.get(anilist_id, 0) < _RETRY_AFTER:
            return None

        key = 'a4k_romaji_%d' % anilist_id
        try:
            stored = database.cache_get(key)
            if isinstance(stored, str):
                stored = json.loads(stored)
        except Exception:
            stored = None
        if isinstance(stored, list) and len(stored) == 2:
            _titles[anilist_id] = (stored[0], stored[1])
            return _titles[anilist_id]

        try:
            response = requests.post(_URL, json={'query': _QUERY, 'variables': {'id': anilist_id}},
                                     timeout=_TIMEOUT)
            if response.status_code != 200:
                raise IOError('HTTP %s' % response.status_code)
            title = response.json()['data']['Media']['title']
            found = (title.get('romaji') or '', title.get('english') or '')
            if not any(found):
                raise ValueError('no title')
        except Exception as e:
            _log('a4kScrapers.romaji: no title for AniList %d: %s' % (anilist_id, type(e).__name__))
            # A cancelled scrape says nothing about AniList
            if 'PreemptiveCancellation' not in type(e).__name__:
                _failed[anilist_id] = time.time()
            return None

        _titles[anilist_id] = found
        try:
            database.cache_insert(key, json.dumps(list(found)))
        except Exception:
            pass
        return found


def _base(name, known):
    """"... 2nd Season" / "... II" reduced to the name a release is filed under."""
    name = _SEASON_SUFFIX_RE.sub('', name)
    # "... 2" / "... II" is dropped only when Seren also knows the title without it
    number = _NUMBER_SUFFIX_RE.search(name)
    if number and name[:number.start()] in known:
        name = name[:number.start()]
    return name


def _cleaned(simple_info):
    names = [simple_info.get('show_title')] + list(simple_info.get('show_aliases') or [])
    return set(clean_title(n) for n in names if isinstance(n, str) and n)


def search_title(simple_info):
    """The title to search beside the show title.

    None: not known (not anime, no AniList id, AniList unreachable): choose as before.
    '':   known, and no title differs from the show title."""
    if not simple_info.get('isanime'):
        return None
    try:
        anilist_id = int(simple_info.get('anilist_id') or 0)
    except (TypeError, ValueError):
        return None
    if anilist_id <= 0:
        return None
    titles = _titles_for(anilist_id)
    if titles is None:
        return None

    known = _cleaned(simple_info)
    show = clean_title(simple_info.get('show_title') or '')
    # English covers a show whose Trakt title already is the romaji
    for title in titles:
        name = _base(clean_title(title.replace(u'\u00d7', ' x ')), known)
        if len(name) >= 3 and not name.isdigit() and name != show:
            return name
    return ''


def with_title(simple_info, title):
    """simple_info that also knows `title`, so the result filter accepts it. Never changes the caller's."""
    if not title or title in _cleaned(simple_info):
        return simple_info
    return dict(simple_info, show_aliases=list(simple_info.get('show_aliases') or []) + [title])


_SEP = r'[\s:~\-]*(?:\((?P<y>(?:19|20)\d\d)(?:-\d{4})?\)[\s\-]*)?'
_MARK = (r'[(\[]?(?:(?:season[ .]?|s)0?(?P<s>\d)(?!\d)|(?P<o>\d)(?:st|nd|rd|th)[ .]season|(?P<r>ii|iii|iv)(?![a-z])'
         r'|(?P<b>[2-9])(?=\s*-\s*\d))[)\]]?')
_SEASONS = r'[(\[]?(?:season[ .]?|s)0?\d[-~](?:s(?:eason)?[ .]?)?0?\d(?!\d)'
_NUMBER = r'[\s\-]*[(\[]?(?:e(?:p(?:isode)?)?[ .]?)?(?P<n>\d{1,3})(?:v\d)?(?![a-z0-9])'
_RANGE_RE = re.compile(u'\\s*(?:[-~\u2013+&]|to(?=\\s))\\s*(?:s\\d{1,2}\\s*)?(?:ep?\\s*)?(?P<to>\\d{1,3})(?![\\dp])')
_MORE_RE = re.compile(u'\\s*(?:[-~\u2013+&,]|to\\s)\\s*(?:s(?:eason)?[ .]?)?\\d|.*\\b(?:s\\d|season|complete|collection)', re.S)
# "10-bit" and "[12 Episodes]" are not episode numbers
_TAG_RE = re.compile(r'\b(?:8|10|12)[ .\-]?bits?\b|\b\d{1,3}\s*(?:eps|episodes)\b')
_ROMAN = {'ii': 2, 'iii': 3, 'iv': 4}


def _int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _own_entry(simple_info, title):
    """True when `title` is AniList's title as it stands, not one with "2nd Season" and the like taken off."""
    titles = _titles.get(_int(simple_info.get('anilist_id'))) or ()
    return any(clean_title(t.replace(u'\u00d7', ' x ')) == title for t in titles if t)


def _names(simple_info, title):
    """The searched title, the show's title and the AniList titles: the names a release may start with."""
    known = _cleaned(simple_info)
    found = {title or '', clean_title(simple_info.get('show_title') or '')}
    for t in _titles.get(_int(simple_info.get('anilist_id'))) or ():
        found.add(_base(clean_title(t.replace(u'\u00d7', ' x ')), known))
    return [n for n in found if len(n) >= 3 and not n.isdigit()]


_COUNT_NOISE_RE = re.compile(r'(?<![a-z0-9])(?:\d{3,4}\s?x\s?\d{3,4}|[hx][ .]?26[45]|(?:19|20)\d\d|(?:vol(?:ume)?s?|chapters?|ch)[ .]*\d+|\d+\s*(?:eps|episodes|kbps|fps)|\d+(?:\.\d+)?\s*[gm]i?b|(?:flac|aac|ac3|eac3|ddp?|opus|mp3)[ .]*\d{3}|(?:hevc|avc)[ .-]*26[45]|\d+\s*of\s*\d+)(?![a-z0-9])')
# "[Group 777]" names a group
_COUNT_TAG_RE = re.compile(r'\[(?!(?:e|ep|episode)[ .])[a-z]{3,}[ .]\d{3,4}\]')
_COUNT_RE = re.compile(r'(?<![a-z0-9.])(?:s\d{1,2}\s?)?(?:e(?:p(?:isodes?)?)?[ .]?)?(\d{3,4})(?:v\d)?(?![a-z0-9])(\.5)?')
_COUNT_RANGE_RE = re.compile(u'(?<![a-z0-9.])(?:s\\d{1,2}\\s?)?(?:e(?:p(?:isodes?)?)?[ .]?)?(\\d{1,4})\\s*(?:->|\\.\\.|[-~\u2013\u2014\uff5e]|(?:to|thru|until)(?=\\s))\\s*(?:s\\d{1,2}\\s?)?(?:ep?[ .]?)?(\\d{3,4})(?![a-z0-9])')
_COUNT_OPEN_RE = re.compile(r'(?<![a-z0-9.])(\d{3,4})\s*(?:\+|[-~]\s*(?:[\])]|$|ongoing|current))')
_RESOLUTIONS = (480, 540, 576, 720, 810, 1080, 1440, 2160)


def _fits_count(name, names, running):
    """For a show numbered straight through: True / False when the release states an episode number or a range, else None."""
    if re.search(r'(?<![0-9])%d[ .]5(?![ .]?[gmt]i?b(?![a-z]))(?=[ .\-]+[a-z])' % running, name):      # "S01E1150.5", a recap special
        return False
    text = _COUNT_TAG_RE.sub(' ', _COUNT_NOISE_RE.sub(' ', name))
    ranges = [(int(a), int(b)) for a, b in _COUNT_RANGE_RE.findall(text) if int(a) < int(b)]
    ranges += [(1, int(b)) for b in re.findall(r'up to (\d{3,4})', text)]
    if any(a <= running <= b for a, b in ranges) or any(int(a) <= running for a in _COUNT_OPEN_RE.findall(text)):
        return True
    # Single numbers count only after the show's name: a group tag may hold one
    ends = [m.end() for n in names for m in re.finditer(
        r'(?<![a-z0-9])' + r'[\W_]+'.join(re.escape(w) for w in n.split()) + r'(?![a-z0-9])', text)]
    found = [(int(n), half) for n, half in _COUNT_RE.findall(text[min(ends):] if ends else text)]
    found = [(n, half) for n, half in found if n not in _RESOLUTIONS or n == running]
    if (running, '') in found:
        return True
    return False if ranges or found else None


def fits(release_title, simple_info, title):
    """False when a release is plainly another episode, or a pack of one other season.

    The result filter is lenient about seasons, and searching the right title brings in every season's
    releases. Only what follows one of the show's names is judged: a two-digit episode number, a range
    that ends before the wanted episode, or a marker naming one other season. Anything else is kept."""
    if not simple_info.get('isanime'):
        return True
    name = re.sub(u"['\u2019`]", '', release_title.lower().replace('_', ' '))
    name = _TAG_RE.sub(' ', name)
    running = running_episode(simple_info)
    if str(simple_info.get('alternative_season') or '') not in ('', str(simple_info.get('season_number'))):
        running = 0
    stated = _fits_count(name, _names(simple_info, title), running) if running else None
    if stated is not None:
        return stated
    covered = []
    for known in sorted(_names(simple_info, title), key=len, reverse=True):
        words = r'[\W_]+'.join(re.escape(w) for w in known.split())
        spans = [m.span() for m in re.finditer(r'(?<![a-z0-9])' + words + r'(?![a-z0-9])', name)]
        inside = [s for s in spans if any(a <= s[0] and s[1] <= b for a, b in covered)]
        covered += spans
        if spans and len(inside) == len(spans):     # "To Love-Ru" within "Motto To Love-Ru"
            continue
        if not _fits_name(name, simple_info, known):
            return False
    return True


def _marked(match):
    digit = match.group('s') or match.group('o') or match.group('b')
    return int(digit) if digit else _ROMAN.get(match.group('r'))


def _entry_seasons(simple_info):
    """The season numbers the AniList entry's own name states: "2nd Season", "Season 3", "Title 2", "II".

    AniList and TVDB do not always count alike, so these are as right as Trakt's."""
    found = set()
    for full in _titles.get(_int(simple_info.get('anilist_id'))) or ():
        name = clean_title(full or '')
        for match in re.finditer(r'\b([2-9])(?:nd|rd|th) season\b|\bseason ([2-9])\b|\s([2-9]|ii|iii|iv)$', name):
            mark = match.group(1) or match.group(2) or match.group(3)
            found.add(_ROMAN.get(mark) or _int(mark))
    return found


def _also_wanted(rest, seasons, running):
    """True when what follows also names the wanted season, or a range holding the running number:
    "- 05 (Season 2)", "(01-24) + S2 (01-23)", "[01-24 + 25-47]"."""
    for match in re.finditer(r'(?<![a-z0-9])(?:(?:season[ .]?|s)0?(\d)(?!\d)|(\d)(?:st|nd|rd|th)[ .]season)', rest):
        if _int(match.group(1) or match.group(2)) in seasons:
            return True
    return any(int(low) <= running <= int(high) for low, high in
               re.findall(r'(?<![\d.])(\d{1,3})\s*[-~+]\s*(\d{1,3})(?![\dp])', rest))


def _fits_name(name, simple_info, title):
    start = r'(?<![a-z0-9])' + r'[\W_]+'.join(re.escape(w) for w in title.split()) + _SEP
    season, episode = _int(simple_info.get('season_number')), _int(simple_info.get('episode_number'))
    alt = (_int(simple_info.get('alternative_season')), _int(simple_info.get('alternative_episode')))
    running = _int(simple_info.get('absolute_number'))
    # Seren wrote the entry's numbers over Trakt's: releases numbered under season 1 are still right
    folded = alt[0] >= 2 and (season, episode) == alt

    own = _entry_seasons(simple_info)
    # The wanted season's numbers, when it is a later one
    later_seasons = {n for n in own | {season, alt[0]} if n >= 2}
    if re.search(start + _SEASONS, name):        # "S01-04", "Season 1~4": a set of seasons
        return True
    # An arc with a title of its own counts from 1; the show's own title, or an id still at the first entry, does not
    first_entry = 0 < _int(simple_info.get('no_seasons')) < season
    arc = title != clean_title(simple_info.get('show_title') or '') and not first_entry \
        and _own_entry(simple_info, title)

    match = re.search(start + '(?:' + _MARK + ')?' + _NUMBER, name)
    if match and len(match.group('n')) < 2:      # fansubs pad episodes: a lone digit is a season or a pack
        return True
    if not match:                                # a season pack: only one that names a single other season
        match = re.search(start + _MARK, name)
        if not match or match.group('b') or _MORE_RE.match(name[match.end():]):
            return True
        if season == 1 and not alt[0] and episode > 12:      # Seren may not know the later season
            return True
        if folded and _marked(match) == 1:
            return True
        return _marked(match) in {season, alt[0]} | own

    rest, number, marked = name[match.end():], int(match.group('n')), _marked(match)
    other_year = bool(match.group('y')) and match.group('y') != str(simple_info.get('year'))
    batch = _RANGE_RE.match(rest)
    if batch:                                    # "- 01 ~ 24" ends before episode 29; "S2 - 01-10" stays
        after = rest[batch.end():]
        if _also_wanted(after, later_seasons, running):
            return True
        if marked:                               # "3rd Season - 01 ~ 25" is that season's pack
            return (marked in {season, alt[0]} | own or (marked == 1 and folded)
                    or (season == 1 and not alt[0] and episode > 12) or bool(_MORE_RE.match(after)))
        if arc and number <= (alt[1] or episode) <= int(batch.group('to')):
            return True
        later = alt[0] >= 2 or season >= 2
        return not (later and not other_year and number <= 1
                    and number < int(batch.group('to')) < running and running > (alt[1] or episode))
    if rest.startswith('.5'):
        return False
    if marked:
        if marked == 1 and folded:
            return number == running if running > episode else True
        return (marked, number) in ((season, episode), alt) or (marked in own and number == (alt[1] or episode)) or (
            marked in {season, alt[0]} | own and marked > 1 and number == running)
    # A later season without a usable running number: nothing to judge an unmarked number by
    if (season >= 2 or alt[0] >= 2) and running <= (alt[1] or episode):
        return True
    if number == running or (season == 1 and not alt[0] and number == episode):
        return True
    if other_year and number in (episode, alt[1]):   # "Title (2023) - 05": the year names the season
        return True
    return (arc and number == (alt[1] or episode)) or _also_wanted(rest, later_seasons, running)
