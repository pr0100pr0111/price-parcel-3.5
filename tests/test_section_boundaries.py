import csv
import tempfile
import unittest
from pathlib import Path
from reproduce import check_section_boundaries


class SectionBoundariesTest(unittest.TestCase):
    def test_different_locator_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            fields = ['site_id', 'url', 'section_name', 'split', 'sha256', 'section_locator']
            row = dict(site_id='a', url='https://a.test/p', section_name='Цены', split='train',
                       sha256='abc', section_locator='{"root":"table","start":0}')
            for name in ('sources.csv', 'sections.csv'):
                with (base / name).open('w', encoding='utf-8', newline='') as stream:
                    writer = csv.DictWriter(stream, fieldnames=fields)
                    writer.writeheader()
                    writer.writerow(row)
            check_section_boundaries(base / 'sources.csv', base / 'sections.csv')
            row['section_locator'] = '{"root":"table","start":1}'
            with (base / 'sections.csv').open('w', encoding='utf-8', newline='') as stream:
                writer = csv.DictWriter(stream, fieldnames=fields)
                writer.writeheader()
                writer.writerow(row)
            with self.assertRaises(ValueError):
                check_section_boundaries(base / 'sources.csv', base / 'sections.csv')
