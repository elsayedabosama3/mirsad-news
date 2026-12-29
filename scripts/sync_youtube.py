#!/usr/bin/env python3
"""Refresh the site-only video listing from the public YouTube Atom feed."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import urlopen
import xml.etree.ElementTree as ET

CHANNEL_ID = 'UC_AaGEyOmpe8bmDF1iQDRkg'
CHANNEL_URL = 'https://www.youtube.com/@mirsad.economy'
FEED_URL = f'https://www.youtube.com/feeds/videos.xml?channel_id={CHANNEL_ID}'
ATOM = '{http://www.w3.org/2005/Atom}'
YT = '{http://www.youtube.com/xml/schemas/2015}'
VIDEO_ID = re.compile(r'[A-Za-z0-9_-]{11}')
MAX_BYTES = 1_000_000
FEED_ATTEMPTS = 4                                  # أول محاولة + ٣ إعادات
FEED_RETRY_DELAYS_S = (30, 60, 120)                # فاصل متزايد بين المحاولات


def refresh(xml, prior):
    root = ET.fromstring(xml)
    if root.tag != ATOM + 'feed' or root.findtext(YT + 'channelId') not in (CHANNEL_ID, CHANNEL_ID[2:]):
        raise ValueError('Unexpected YouTube feed or channel')
    incoming = {}
    for entry in root.findall(ATOM + 'entry'):
        vid = entry.findtext(YT + 'videoId', '')
        title = entry.findtext(ATOM + 'title', '').strip()
        stamp = entry.findtext(ATOM + 'published', '')
        if entry.findtext(YT + 'channelId') != CHANNEL_ID or not VIDEO_ID.fullmatch(vid) or not title or not stamp:
            raise ValueError('Malformed video entry; leaving archive untouched')
        at = datetime.fromisoformat(stamp.replace('Z', '+00:00'))
        if at.utcoffset() is None:
            raise ValueError('Unqualified publication time')
        incoming[vid] = {'id': vid, 't': title, 'at': int(at.timestamp() * 1000)}
    if not incoming:
        raise ValueError('Empty YouTube feed; leaving archive untouched')
    archive = {v['id']: v for v in prior['videos']}
    archive.update(incoming)
    return {**prior, 'channel': 'مرصد الاقتصادية', 'url': CHANNEL_URL,
            'videos': sorted(archive.values(), key=lambda v: (-v['at'], v['id']))}


def fetch_feed(url=FEED_URL, attempts=FEED_ATTEMPTS, delays=FEED_RETRY_DELAYS_S,
               opener=urlopen, sleep=time.sleep):
    """Read the channel feed, retrying transient failures with growing delays.

    YouTube answers the public Atom feed with a bare 503 in some windows (the 06:00 UTC
    run failed three days in a row on 27-29 Dec 2026) while every other slot succeeds, so
    a short fixed delay was not enough. Attempts now wait 30s, then 60s, then 120s and
    log the status code plus any Retry-After header for diagnosis. Non-transient responses
    (4xx) still raise immediately, and the last error is re-raised once attempts run out.
    """
    last = None
    detail = ''
    for attempt in range(1, attempts + 1):
        try:
            with opener(url, timeout=20) as response:
                return response.read(MAX_BYTES + 1)
        except HTTPError as exc:
            if exc.code < 500:
                raise
            last = exc
            retry_after = (exc.headers or {}).get('Retry-After')
            detail = f'HTTP {exc.code}'
            if retry_after:
                detail += f', Retry-After: {retry_after}'
        except URLError as exc:
            last = exc
            detail = f'network error: {exc.reason}'
        if attempt < attempts:
            wait = delays[min(attempt - 1, len(delays) - 1)]
            print(f'feed attempt {attempt}/{attempts} failed ({detail}); retrying in {wait}s', flush=True)
            sleep(wait)
    print(f'feed failed after {attempts} attempts ({detail})', flush=True)
    raise last


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=Path('data/videos.json'))
    parser.add_argument('--feed-file', type=Path, help='Use a local Atom fixture for testing')
    args = parser.parse_args()
    prior = json.loads(args.out.read_text(encoding='utf-8'))
    if args.feed_file:
        xml = args.feed_file.read_bytes()
    else:
        xml = fetch_feed()
    if len(xml) > MAX_BYTES:
        raise ValueError('YouTube feed exceeds size limit')
    new = refresh(xml, prior)
    if new == prior:
        print(f'No changes; {len(new["videos"])} archived video(s)')
        return
    with tempfile.NamedTemporaryFile(dir=args.out.parent, delete=False, mode='w', encoding='utf-8') as tmp:
        try:
            tmp.write(json.dumps(new, ensure_ascii=False, indent=2) + '\n')
            tmp.close()
            Path(tmp.name).replace(args.out)
        finally:
            Path(tmp.name).unlink(missing_ok=True)
    print(f'{len(prior["videos"])} -> {len(new["videos"])} archived video(s)')


if __name__ == '__main__':
    main()
