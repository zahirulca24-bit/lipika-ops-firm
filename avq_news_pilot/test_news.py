import unittest,tempfile
from pathlib import Path
from avq_news.collector import parse,run
class Tests(unittest.TestCase):
 def test_audit(self):
  self.assertEqual(len(parse('<a href="/notice/1">Expression of Interest for Internal Audit</a><a href="/about">About us</a>', 'https://example.org','audit_opp')),1)
 def test_reg(self):
  self.assertEqual(len(parse('<a href="/a.pdf">VAT circular 12/2026</a><a href="/x.exe">Tax circular</a><a href="/c">Circulars</a>','https://example.org','reg_watch')),1)
 def test_dedupe(self):
  with tempfile.TemporaryDirectory() as d:
   s=[{'name':'test','url':'https://example.org','task':'audit_opp'}]; f=lambda u:'<a href="/1">Internal audit EOI</a>'
   self.assertEqual(run('audit_opp',Path(d),s,f)['new'],1)
   self.assertEqual(run('audit_opp',Path(d),s,f)['new'],0)
 def test_failure(self):
  with tempfile.TemporaryDirectory() as d:
   def f(u): raise OSError('blocked')
   self.assertEqual(run('reg_watch',Path(d),[{'name':'test','url':'https://example.org','task':'reg_watch'}],f)['status'],'error')
 def test_empty(self):
  with tempfile.TemporaryDirectory() as d:
   self.assertEqual(run('reg_watch',Path(d),[{'name':'test','url':'https://example.org','task':'reg_watch'}],lambda u:'<html></html>')['status'],'review_required')
if __name__=='__main__': unittest.main()
