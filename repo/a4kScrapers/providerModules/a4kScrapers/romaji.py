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

from .source_utils import clean_title, tools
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


_MARK = r'(?:(?:season[ .]?|s)0?(?P<s>\d)(?!\d)|(?P<o>\d)(?:st|nd|rd|th)[ .]season|(?P<r>ii|iii|iv)(?![a-z])|(?P<b>[2-9])(?=\s*-\s*\d))'
_NUMBER = r'[\s\-]*(?:e(?:p(?:isode)?)?[ .]?)?(?P<n>\d{1,3})(?:v\d)?(?![a-z0-9])'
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


def fits(release_title, simple_info, title):
    """False when a release filed under the searched title is plainly one other episode.

    The result filter is lenient about seasons, and searching the right title brings in every season's
    releases. Only a single episode number right after the title is judged; packs are left to the filter."""
    if not title:
        return True
    name = release_title.lower().replace('_', ' ')
    words = r'[\W_]+'.join(re.escape(w) for w in title.split())
    match = re.search(words + r"[\s:~\-]*(?:\((?:19|20)\d\d\)[\s\-]*)?(?:" + _MARK + r')?' + _NUMBER, name)
    if not match:
        return True
    # Fansubs pad episode numbers: a lone digit is a season or a pack ("Title 2 [BD]", "Season 1-2")
    if len(match.group('n')) < 2:
        return True
    rest = name[match.end():]
    if re.match(u'\\s*(?:[-~\u2013+&]|to(?=\\s))\\s*(?:s\\d{1,2}\\s*)?(?:ep?\\s*)?\\d{1,3}(?![\\dp])', rest):  # a batch, "01 - 24"
        return True
    if rest.startswith('.5'):
        return False

    season, episode = _int(simple_info.get('season_number')), _int(simple_info.get('episode_number'))
    alt = (_int(simple_info.get('alternative_season')), _int(simple_info.get('alternative_episode')))
    running = _int(simple_info.get('absolute_number'))
    number = int(match.group('n'))
    marked = match.group('s') or match.group('o') or match.group('b')
    marked = int(marked) if marked else _ROMAN.get(match.group('r'))
    if marked:
        if (marked, number) in ((season, episode), alt):
            return True
        return marked in (season, alt[0]) and marked > 1 and number == running
    if number == running or (season == 1 and not alt[0] and number == episode):
        return True
    # An arc with a title of its own counts from 1 again
    return _own_entry(simple_info, title) and number == (alt[1] or episode)
