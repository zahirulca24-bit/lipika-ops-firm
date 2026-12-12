import json
import unittest
from datetime import datetime, timedelta
from avq_news.collector import BDT, parse, fetch


class Sources(unittest.TestCase):
    def test_nbr(self):
        now = datetime.now(BDT)
        def row(days, title):
            date = (now - timedelta(days=days)).strftime('%d-%m-%Y')
            return (f'<tr><td>1</td><td>{title}</td><td>{date}</td>'
                    f'<td><a href="/uploads/{days}.pdf">Download</a></td></tr>')
        html = '<nav><a href="/tax">Income Tax circulars</a></nav><table>'
        html += row(2, 'Income tax circular for businesses') + row(95, 'Old VAT circular')
        html += row(1, 'Transfer order of VAT officer') + row(-1, 'Future tax circular')
        rows = parse(html+'</table>', 'https://nbr.gov.bd/', 'reg_watch')
        self.assertEqual([r['title'] for r in rows], ['Income tax circular for businesses'])

    def test_icab(self):
        html = ('<table><tr><td>05_Feb-24</td><td>Professional services circular</td>'
                '<td><a href="/a b.pdf">View</a></td></tr></table>')
        data = json.dumps({'page_data': {'contents': {'description': html}}})
        row, = parse(data, 'https://www.icab.org.bd/', 'reg_watch')
        self.assertEqual(row['publication_date'], '2024-02-05')
        self.assertTrue(row['url'].endswith('a%20b.pdf'))

    def test_bppa(self):
        today = datetime.now(BDT)
        def row(delta):
            return ('<tr><td>1</td><td><a href="/advertisement-services/details-1.html">'
                    'Internal Audit Services</a></td><td>Agency</td>'
                    f'<td>{today:%d/%m/%Y}</td><td>{today+timedelta(days=delta):%d/%m/%Y} 12:30</td></tr>')
        base = 'https://www.bppa.gov.bd/'
        self.assertEqual(parse(row(-1),base,'audit_opp'), [])
        self.assertEqual(len(parse(row(3),base,'audit_opp')),1)
        with self.assertRaises(ValueError):
            fetch('http://www.bppa.gov.bd/')
