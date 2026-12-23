"""Exercise queue loading, a failed request and idempotent collector restart offline."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import requests
import collector.collector as collector


class CollectorResumeTests(unittest.TestCase):
    def test_queue_and_retry_one_failed_page(self):
        category, queue = collector.load_sites()
        self.assertEqual(len(queue), 320)
        self.assertEqual(len({row['url'] for row in queue}), 320)
        selected = queue[:2]
        phase = ['first']
        calls = []

        def get_page(session, url, timeout):
            calls.append((phase[0], url))
            if phase[0] == 'first' and url == selected[0]['url']:
                raise requests.Timeout('simulated offline failure')
            response = requests.Response()
            response.status_code = 200
            response.url = url
            response._content = b'<html><title>ok</title><table><tr><td>test</td></tr></table></html>'
            response.headers['Content-Type'] = 'text/html; charset=utf-8'
            return response

        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            with patch.object(collector, 'PROJECT_ROOT', folder), \
                    patch.object(collector, 'DATA_DIR', folder), \
                    patch.object(collector, 'STATE_DB', folder / 'state.sqlite'), \
                    patch.object(collector, 'HTML_DIR', folder / 'html'), \
                    patch.object(collector, 'SOURCES_CSV', folder / 'sources.csv'), \
                    patch.object(collector, 'load_sites', return_value=(category, selected)), \
                    patch.object(requests.Session, 'get', get_page), \
                    patch('time.sleep'), \
                    patch.object(sys, 'argv', ['collector', '--limit', '10', '--delay', '0']):
                self.assertEqual(collector.main(), 1)
                phase[0] = 'resume'
                self.assertEqual(collector.main(), 0)
                with patch.object(sys, 'argv', ['collector', '--limit', '10', '--delay', '5']), \
                        patch('time.sleep') as wait:
                    phase[0] = 'empty'
                    self.assertEqual(collector.main(), 0)
                    wait.assert_not_called()
        self.assertEqual([url for stage, url in calls if stage == 'resume'], [selected[0]['url']])


if __name__ == '__main__':
    unittest.main()
