"""Conservative sequence repair for public, DVR-enabled YouTube Live HLS."""
import hashlib
import json
from dataclasses import replace
from urllib.parse import urlsplit

import continuity
from continuity import Playlist, Source, fetch
from link_pair import video_key

MAX_HISTORY = 3600


def check_dvr(source):
    if not source.youtube:
        raise ValueError('YouTube source required')
    key = video_key(source.url)
    data, _ = continuity.get('https://www.youtube.com/watch?v='+key, 12*continuity.MiB)
    raw = data.decode().partition('ytInitialPlayerResponse = ')[2]
    info, _ = json.JSONDecoder().raw_decode(raw)
    video = info.get('videoDetails', {})
    if (info.get('playabilityStatus', {}).get('status') != 'OK'
            or video.get('videoId') != key or video.get('isLive') is not True
            or video.get('isLiveDvrEnabled') is not True):
        raise ValueError('Live DVR not confirmed')


def earlier(listing, first):
    """Infer a fixed-duration sequence only when every published entry agrees."""
    parts = listing.parts
    if listing.complete or listing.event or len(parts) < 3:
        raise ValueError('Need active live playlist')
    base = parts[0]
    if (base.utc is None or first < 0 or first > base.number or
            not 1 <= base.seconds <= 10 or (parts[-1].number-first)*base.seconds > MAX_HISTORY):
        raise ValueError('Unsupported DVR interval')
    url = urlsplit(base.url)
    marker = f'/sq/{base.number}/'
    if (url.scheme != 'https' or not (url.hostname or '').endswith('.googlevideo.com')
            or url.username or url.password or url.path.count(marker) != 1
            or url.query or url.fragment):
        raise ValueError('Unknown segment addressing')
    def at(n):
        return replace(base, number=n, utc=base.utc+(n-base.number)*base.seconds,
                       url=base.url.replace(marker, f'/sq/{n}/'))
    for i, p in enumerate(parts):
        want = at(base.number+i)
        if (p.number != want.number or p.url != want.url or p.utc is None
                or abs(p.utc-want.utc) > .002 or p.seconds != base.seconds or p.digest):
            raise ValueError('Unstable DVR sequence')
    return [at(n) for n in range(first,base.number)]


def prime(source, listing, first):
    """Rehearsal only. Seed a genuine reserve using the existing broadcast."""
    check_dvr(source)
    return Playlist(earlier(listing,first)+listing.parts,False,'')


def repair(source, head, witnesses, expected):
    if head-1 not in witnesses or expected is None:
        raise ValueError('Missing pre-outage witness')
    check_dvr(source)
    fresh = Source(source.url,source.quality,True).read()
    if fresh.parts[0].number <= head:
        return []
    prior, *parts = earlier(fresh,head-1)
    seconds, digest = witnesses[head-1]
    if (seconds != prior.seconds or abs(prior.utc+seconds-expected) > .01
            or hashlib.sha256(fetch(prior).body).hexdigest() != digest):
        raise ValueError('DVR does not join the last intact segment')
    # All returned parts still go through the ordinary TS, PTS and peer checks.
    return parts
