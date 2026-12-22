"""Offline restart check with the recorded HTTP outcomes and original HTML."""
import json
from pathlib import Path
import tempfile
from unittest.mock import patch

import requests
from collector import expand


def main():
    rows = [r for r in expand.PILOT if r['page_id'] == r['site_id']]
    logs = {}
    for r in rows:
        path = expand.OUT / r['site_id'] / 'requests.jsonl'
        for line in path.read_text().splitlines():
            item = json.loads(line)
            logs[item['url']] = (path.parent, item)
    calls = []
    stop = len(logs) // 2

    def get(url, **kwargs):
        if len(calls) == stop:
            raise KeyboardInterrupt
        assert url not in calls
        calls.append(url)
        folder, item = logs[url]
        if 'error' in item:
            raise requests.ConnectionError(item['error'])
        response = requests.Response()
        response.status_code = item['status']
        response.headers['Content-Type'] = item['mime']
        if 'file' in item:
            response._content = (folder / item['file']).read_bytes()
        return response

    def run():
        for row in rows:
            expand.collect(row)

    with tempfile.TemporaryDirectory() as tmp, patch.object(expand, 'OUT', Path(tmp)), \
            patch.object(requests.Session, 'get', side_effect=get), patch('time.sleep'), \
            patch('sys.argv', ['expand','100']):
        try:
            run()
        except KeyboardInterrupt:
            assert len(calls) == stop
        else:
            raise AssertionError('missing interruption')
        before = len(calls)
        stop = -1
        run()
        assert set(calls) == set(logs)
        run()
        for folder, item in logs.values():
            if 'file' in item:
                assert (Path(tmp)/folder.name/item['file']).read_bytes() == (folder/item['file']).read_bytes()
        print(json.dumps(dict(mode='offline replay', attempts=len(calls), before=before,
                              resumed=len(calls)-before, repeat=0, duplicate_requests=0,
                              identical_html=sum('file' in item for _, item in logs.values())), indent=2))


if __name__ == '__main__':
    main()
