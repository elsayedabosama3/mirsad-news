import unittest
import xml.etree.ElementTree as ET

from urllib.error import HTTPError, URLError

from sync_youtube import CHANNEL_ID, CHANNEL_URL, fetch_feed, refresh


def feed(entries, channel=CHANNEL_ID[2:]):
    return f'''<feed xmlns="http://www.w3.org/2005/Atom"
      xmlns:yt="http://www.youtube.com/xml/schemas/2015">
      <yt:channelId>{channel}</yt:channelId>{entries}</feed>'''.encode()


def entry(vid='NewVideo001', channel=CHANNEL_ID, stamp='2026-12-14T15:00:20Z'):
    return f'''<entry><yt:channelId>{channel}</yt:channelId><yt:videoId>{vid}</yt:videoId>
      <title>New video &amp; details</title><published>{stamp}</published></entry>'''


class PublicVideoFeedTests(unittest.TestCase):
    def setUp(self):
        self.archive = {'url': CHANNEL_URL, 'videos': [
            {'id': 'OldVideo001', 't': 'Older', 'at': 1760000000000},
            {'id': 'NewVideo001', 't': 'Old title', 'at': 1760000000001},
        ]}

    def test_merges_without_losing_archive_or_duplicating(self):
        updated = refresh(feed(entry()), self.archive)
        self.assertEqual([v['id'] for v in updated['videos']], ['NewVideo001', 'OldVideo001'])
        self.assertEqual(updated['videos'][0]['t'], 'New video & details')
        self.assertEqual(updated, refresh(feed(entry()), updated))
        self.assertEqual(self.archive['videos'][1]['t'], 'Old title')

    def test_wrong_channel_rejected(self):
        for xml in [feed(entry(), channel='wrong'), feed(entry(channel='wrong'))]:
            with self.subTest(xml=xml), self.assertRaises(ValueError):
                refresh(xml, self.archive)

    def test_empty_and_malformed_feed_rejected(self):
        for xml in [feed(''), feed(entry(vid='bad!')), feed(entry(stamp='2026-12-14T15:00:20')), b'<html/>']:
            with self.subTest(xml=xml), self.assertRaises(ValueError):
                refresh(xml, self.archive)
        with self.assertRaises(ET.ParseError):
            refresh(b'<invalid', self.archive)


class FetchFeedRetryTests(unittest.TestCase):
    def _opener(self, errors, payload=b'<feed/>'):
        calls = []

        def opener(url, timeout=20):
            calls.append(url)
            if len(calls) <= len(errors):
                raise errors[len(calls) - 1]
            class Response:
                def __enter__(self_inner):
                    return self_inner

                def __exit__(self_inner, *exc):
                    return False

                def read(self_inner, size):
                    return payload
            return Response()
        return opener, calls

    def test_retries_5xx_with_growing_delays(self):
        sleeps = []
        err = HTTPError('u', 503, 'Service Unavailable', {}, None)
        opener, calls = self._opener([err, err])
        out = fetch_feed(opener=opener, sleep=sleeps.append)
        self.assertEqual(out, b'<feed/>')
        self.assertEqual(len(calls), 3)
        self.assertEqual(sleeps, [30, 60])

    def test_network_error_also_retried(self):
        sleeps = []
        opener, calls = self._opener([URLError('timed out')])
        fetch_feed(opener=opener, sleep=sleeps.append)
        self.assertEqual(len(calls), 2)
        self.assertEqual(sleeps, [30])

    def test_gives_up_after_last_attempt(self):
        sleeps = []
        err = HTTPError('u', 503, 'Service Unavailable', {}, None)
        opener, calls = self._opener([err] * 4)
        with self.assertRaises(HTTPError):
            fetch_feed(opener=opener, sleep=sleeps.append)
        self.assertEqual(len(calls), 4)
        self.assertEqual(sleeps, [30, 60, 120])

    def test_client_error_raises_immediately(self):
        sleeps = []
        err = HTTPError('u', 404, 'Not Found', {}, None)
        opener, calls = self._opener([err])
        with self.assertRaises(HTTPError):
            fetch_feed(opener=opener, sleep=sleeps.append)
        self.assertEqual(len(calls), 1)
        self.assertEqual(sleeps, [])


if __name__ == '__main__':
    unittest.main()
