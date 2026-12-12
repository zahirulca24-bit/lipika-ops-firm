"""Bounded collection of public candidates. No scheduled or remote writes."""
from contextlib import closing
import argparse, json, re, sqlite3, uuid, hashlib, csv, ssl
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit, quote
from urllib.request import Request, build_opener, HTTPSHandler, HTTPRedirectHandler
import certifi
from bs4 import BeautifulSoup

BDT = timezone(timedelta(hours=6))
PAT = {
    'audit_opp': r'\baudit(?:ors?|ing)?\b|নিরীক্ষা|অডিট|accounting outsourcing|bookkeeping',
    'reg_watch': r'\b(circular|notification|directive|gazette|vat|tax|accounting standard)\b|প্রজ্ঞাপন|পরিপত্র|আয়কর|আয়কর|ভ্যাট|শুল্ক',
}


def date_value(value):
    for fmt in ('%d/%m/%Y', '%d-%m-%Y', '%d_%b-%y'):
        try:
            return datetime.strptime(value.strip(), fmt).date()
        except ValueError:
            continue
    return None


def parse(html, base, task):
    host = urlsplit(base).hostname
    icab = host == 'www.icab.org.bd'
    nbr = host == 'nbr.gov.bd'
    if icab and html.lstrip().startswith('{'):
        html = json.loads(html)['page_data']['contents']['description']
    soup = BeautifulSoup(html, 'lxml')
    for tag in soup.select('nav,header,footer,.navbar,.dropdown-menu,[role="navigation"]'):
        tag.decompose()
    rows, seen = [], set()
    today = datetime.now(BDT).date()
    for a in soup.select('a[href]'):
        href = a['href'].strip()
        if not href or href.startswith('#'):
            continue
        u = urlsplit(urljoin(base, href))
        path = u.path.lower()
        if u.scheme != 'https' or u.hostname != host or u.username or path.endswith(('.exe','.zip','.msi','.apk','.js','.dll')):
            continue
        title = ' '.join(a.stripped_strings)
        published = deadline = None
        tr = a.find_parent('tr')
        cells = [c.get_text(' ', strip=True) for c in tr.select('td')] if tr else []
        if icab:
            if len(cells) != 3 or not path.endswith('.pdf'):
                continue
            published, title = date_value(cells[0]), cells[1]
            if not published or published > today:
                continue
        elif nbr:
            if not path.startswith('/uploads/') or not path.endswith('.pdf') or len(cells) not in (4,6):
                continue
            published = date_value(cells[2])
            title = cells[3] if len(cells) == 6 else cells[1]
            if not published or not 0 <= (today - published).days <= 90:
                continue
            if re.search(r'transfer|posting|promotion|বদলি|পদোন্নতি|বরখাস্ত|পিআরএল|অবসর|ছুটি|প্রেষণ', title, re.I):
                continue
            if len(cells) == 4 and not re.search(r'আয়কর|আয়কর|ভ্যাট|শুল্ক|মূল্য সংযোজন|করদাতা|রিটার্ন|\b(tax|VAT|customs)\b', title, re.I):
                continue
        else:
            if not re.search(PAT[task], title, re.I):
                continue
            if host == 'www.bppa.gov.bd':
                if len(cells) < 5 or not path.startswith('/advertisement-services/details-'):
                    continue
                published, deadline = date_value(cells[3]), date_value(cells[4].split(' ')[0])
                if not published or not deadline or deadline < today or published > today:
                    continue
        title = ' '.join(title.split())
        if len(title) < 12 or re.fullmatch(r'(tax|vat|audit|circulars?(/circular letters)?|notifications?|gazette|tax circulars?|vat circulars?)', title, re.I):
            continue
        link = urlunsplit((u.scheme,u.netloc,quote(u.path,safe="/%:,()&+-_."),u.query,''))
        key = hashlib.sha256((task+'|'+link+'|'+title.casefold()).encode()).hexdigest()
        if key not in seen:
            seen.add(key)
            rows.append(dict(key=key,title=title,url=link,verification='candidate_review_required',
                             publication_date=published.isoformat() if published else None,
                             deadline=deadline.isoformat() if deadline else None,eligibility=None))
    return rows


class SameHost(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        if target.scheme != 'https' or target.hostname != urlsplit(req.full_url).hostname:
            raise ValueError('redirect requires review')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url):
    if urlsplit(url).scheme != 'https':
        raise ValueError('HTTPS required')
    context = ssl.create_default_context()
    context.load_verify_locations(cafile=certifi.where())
    opener = build_opener(SameHost(), HTTPSHandler(context=context))
    with opener.open(Request(url,headers={'User-Agent':'AVENQUIS-Pilot/1.0'}),timeout=15) as r:
        mime = r.headers.get_content_type()
        if mime != 'text/html' and not (urlsplit(url).hostname == 'www.icab.org.bd' and mime == 'application/json'):
            raise ValueError('unexpected source type')
        b = r.read(2_000_001)
        if len(b) > 2_000_000:
            raise ValueError('response too large')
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
