"""Synthetic fixtures only. No calls to the exchange or database."""
import unittest
from unittest.mock import patch

import httpx
from app.collectors.dse import fetch_prices


class DseParser(unittest.TestCase):
    def parse(self, table):
        response = httpx.Response(200, text=table, request=httpx.Request('GET','https://example.invalid/'))
        with patch('app.collectors.dse.httpx.get', return_value=response):
            return fetch_prices()

    def test_three_synthetic_rows(self):
        rows = ''.join(f'<tr><td>TEST{i}</td><td>{i}.5</td><td>1,000</td></tr>'
                       for i in range(1,4))
        results = self.parse('<table><tr><th>Trading Code</th><th>LTP</th><th>Volume</th></tr>'
                             + rows + '</table>')
        self.assertEqual([r['ticker'] for r in results], ['TEST1','TEST2','TEST3'])
        self.assertEqual([r['ltp'] for r in results], [1.5,2.5,3.5])
        self.assertTrue(all(r['volume'] == 1000 for r in results))

    def test_no_price(self):
        self.assertEqual(self.parse('<table><tr><th>Trading Code</th></tr>'
                                    '<tr><td>TEST</td></tr></table>'), [])
