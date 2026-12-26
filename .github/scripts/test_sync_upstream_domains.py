import unittest
from unittest.mock import Mock, call, patch
from urllib.error import HTTPError

import sync_upstream_domains


def http_error(status):
    return HTTPError(sync_upstream_domains.UPSTREAM_URL, status, "error", None, None)


class FetchUpstreamSourceTests(unittest.TestCase):
    @patch("sync_upstream_domains.time.sleep")
    @patch("sync_upstream_domains.urlopen")
    def test_retries_transient_http_error_then_returns_source(self, urlopen, sleep):
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.read.return_value = b"custom_domains = {}"
        urlopen.side_effect = [http_error(503), response]

        source = sync_upstream_domains.fetch_upstream_source()

        self.assertEqual(source, "custom_domains = {}")
        self.assertEqual(urlopen.call_count, 2)
        sleep.assert_called_once_with(1)

    @patch("sync_upstream_domains.time.sleep")
    @patch("sync_upstream_domains.urlopen", side_effect=http_error(404))
    def test_does_not_retry_non_transient_http_error(self, urlopen, sleep):
        with self.assertRaises(HTTPError):
            sync_upstream_domains.fetch_upstream_source()

        urlopen.assert_called_once()
        sleep.assert_not_called()

    @patch("sync_upstream_domains.time.sleep")
    @patch("sync_upstream_domains.urlopen", side_effect=http_error(503))
    def test_raises_after_maximum_attempts(self, urlopen, sleep):
        with self.assertRaises(HTTPError):
            sync_upstream_domains.fetch_upstream_source()

        self.assertEqual(urlopen.call_count, sync_upstream_domains.MAX_FETCH_ATTEMPTS)
        sleep.assert_has_calls([call(1), call(2), call(4), call(8)])


if __name__ == "__main__":
    unittest.main()
