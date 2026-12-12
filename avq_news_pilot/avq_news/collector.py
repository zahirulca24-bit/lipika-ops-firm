from contextlib import closing
"""Bounded candidate collector; no scheduler, credentials or remote writes."""
import argparse, json, re, sqlite3, uuid, hashlib, csv
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urljoin,urlsplit,urlunsplit
from urllib.request import Request,urlopen
from html.parser import HTMLParser
BDT=timezone(timedelta(hours=6))
PAT={'audit_opp':r'\baudit(?:or|ing)?\b|à¦¨à¦¿à¦°à§€à¦•à§à¦·à¦¾|à¦…à¦¡à¦¿à¦Ÿ|accounting outsourcing|bookkeeping', 'reg_watch':r'\b(circular|notification|directive|gazette|vat|tax|accounting standard)\b|à¦ªà§à¦°à¦œà§à¦žà¦¾à¦ªà¦¨|à¦ªà¦°à¦¿à¦ªà¦¤à§à¦°|à¦•à¦°|à¦­à§à¦¯à¦¾à¦Ÿ'}
class Links(HTMLParser):
 def __init__(self): super().__init__(convert_charrefs=True); self.href=None; self.parts=[]; self.rows=[]
 def handle_starttag(self,tag,attrs):
  if tag=='a': self.href=dict(attrs).get('href'); self.parts=[]
 def handle_data(self,data):
  if self.href is not None: self.parts.append(data)
 def handle_endtag(self,tag):
  if tag=='a' and self.href is not None:
   self.rows.append((self.href,' '.join(' '.join(self.parts).split()))); self.href=None

def parse(html,base,task):
 p=Links(); p.feed(html); rows=[]; seen=set()
 for href,title in p.rows:
  if not href or href.startswith('#') or len(title)<12 or not re.search(PAT[task],title,re.I): continue
  u=urlsplit(urljoin(base,href)); path=u.path.lower()
  if u.scheme not in ('http','https') or u.hostname!=urlsplit(base).hostname or path.endswith(('.exe','.zip','.msi','.apk','.js','.dll')): continue
  if re.fullmatch(r'(tax|vat|audit|circulars?|notifications?|gazette|tax circulars?|vat circulars?)',title,re.I): continue
  link=urlunsplit((u.scheme,u.netloc,u.path,u.query,'')); key=hashlib.sha256((task+'|'+link+'|'+title.casefold()).encode()).hexdigest()
  if key in seen: continue
  seen.add(key); rows.append(dict(key=key,title=title,url=link,verification='candidate_review_required',publication_date=None,deadline=None,eligibility=None))
 return rows

def fetch(url):
 with urlopen(Request(url,headers={'User-Agent':'AVENQUIS-Pilot/1.0'}),timeout=12) as r:
  if urlsplit(r.geturl()).hostname!=urlsplit(url).hostname: raise ValueError('cross-host redirect: review required')
  if 'html' not in r.headers.get('Content-Type','').lower(): raise ValueError('not HTML')
  b=r.read(2_000_001)
  if len(b)>2_000_000: raise ValueError('response too large')
  return b.decode(r.headers.get_content_charset() or 'utf-8',errors='replace')

def run(task,root,sources,fetcher=fetch):
 if task not in PAT: raise ValueError('unknown task')
 root=Path(root); root.mkdir(parents=True,exist_ok=True); rid=uuid.uuid4().hex; out=root/rid; out.mkdir(); logs=[]; candidates=[]; new=[]; started=datetime.now(BDT).isoformat()
 with closing(sqlite3.connect(root/'seen.sqlite3',timeout=15)) as db, db:
  db.execute('CREATE TABLE IF NOT EXISTS seen (key TEXT PRIMARY KEY, record TEXT NOT NULL)')
  for s in [x for x in sources if x['task']==task and x.get('enabled',True)][:10]:
   log={'source':s['name'],'url':s['url'],'started':datetime.now(BDT).isoformat(),'fetched':0,'new':0,'duplicates':0}
   try:
    html=fetcher(s['url']); evidence=out/f'source_{len(logs)+1}.html'; evidence.write_text(html,encoding='utf-8'); log['evidence']=evidence.name
    rows=parse(html,s['url'],task); log['fetched']=len(rows)
    for row in rows:
     row.update(source=s['name'],collected_at=datetime.now(BDT).isoformat()); candidates.append(row)
     cur=db.execute('INSERT OR IGNORE INTO seen VALUES (?,?)',(row['key'],json.dumps(row,ensure_ascii=False)))
     if cur.rowcount: new.append(row); log['new']+=1
     else: log['duplicates']+=1
    log['status']='candidates' if rows else 'review_required'
   except Exception as e: log.update(status='error',error=type(e).__name__+': '+str(e))
   log['finished']=datetime.now(BDT).isoformat(); logs.append(log)
 status='error' if logs and all(x['status']=='error' for x in logs) else 'review_required' if not candidates or any(x['status']!='candidates' for x in logs) else 'candidates_review_required'
 result=dict(run_id=rid,task=task,status=status,started=started,finished=datetime.now(BDT).isoformat(),new=len(new),candidates=len(candidates),sources=logs,output=str(out))
 for name,data in [('result',result),('candidates',candidates),('new',new)]: (out/(name+'.json')).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
 for name,rows,fields in [('candidates',candidates,['source','title','url','publication_date','deadline','eligibility','verification','collected_at','key']),('source_log',logs,['source','url','status','fetched','new','duplicates','error','evidence','started','finished'])]:
  with (out/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
   w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore'); w.writeheader(); w.writerows({k: ('\''+v if isinstance(v,str) and v.startswith(('=','+','-','@','\t','\r')) else v) for k,v in row.items()} for row in rows)
 return result

def main():
 p=argparse.ArgumentParser(); p.add_argument('task',choices=PAT); p.add_argument('--sources',required=True); p.add_argument('--output',required=True); a=p.parse_args(); r=run(a.task,Path(a.output),json.loads(Path(a.sources).read_text(encoding='utf-8'))); print(json.dumps(r,ensure_ascii=True)); return 2 if r['status']=='error' else 3 if r['status']=='review_required' else 0
if __name__=='__main__': raise SystemExit(main())
