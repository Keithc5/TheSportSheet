"""Collect and validate native football standings and the PDC World Championship draw.

Never replace the last known good table with an incomplete or older season.
Darts advances only when both participants and a valid final set score are verified.
"""
import argparse
import concurrent.futures
import datetime as dt
import json
import pathlib
import re
import unicodedata
import urllib.request
from html.parser import HTMLParser

ROOT = pathlib.Path(__file__).resolve().parent
DATA = ROOT / 'data' / 'competitions.json'
DRAW = ROOT / 'data' / 'darts-draw-seed.json'
LEAGUES = {
    'eng.1': ('soccer-eng.1', [20]), 'eng.2': ('soccer-eng.2', [24]),
    'esp.1': ('soccer-esp.1', [20]), 'ger.1': ('soccer-ger.1', [18]),
    'ita.1': ('soccer-ita.1', [20]), 'fra.1': ('soccer-fra.1', [18]),
    'por.1': ('soccer-por.1', [18]), 'ned.1': ('soccer-ned.1', [18]),
    'bel.1': ('soccer-bel.1', [18]), 'uefa.champions': ('soccer-uefa.champions', [36]),
    'uefa.europa': ('soccer-uefa.europa', [36]),
    'uefa.nations': ('soccer-nations', [4]*12+[3]*2),
    'fifa.world': ('soccer-fifa.world', [4]*12),
    'eng.w.1': ('soccer-wsl', [14]),
}
STAT_KEYS = {'rank':'rank','p':'gamesPlayed','w':'wins','d':'ties','l':'losses',
             'gf':'pointsFor','ga':'pointsAgainst','gd':'pointDifferential','pts':'points'}
WINS = [3,3,4,4,5,6,7]
DAVES_DRAW = 'https://dave.sport/darts/world-darts-championship/draw/'

def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')

def get(url):
    req = urllib.request.Request(url, headers={'User-Agent':'TheSportSheet/1.0 (public sports data)', 'Accept':'application/json,text/html;q=0.9,*/*;q=0.1'})
    with urllib.request.urlopen(req, timeout=20) as res:
        return res.read().decode('utf-8', errors='replace')

def number(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not v == int(v):
        raise ValueError('Non-integer statistic')
    return int(v)

def validate_table(table, sizes):
    groups=table['groups']
    if sorted(len(g['rows']) for g in groups)!=sorted(sizes):
        raise ValueError('Incomplete table or unexpected competition format')
    names=set()
    for group in groups:
        rows=group['rows']
        for i,r in enumerate(rows):
            prev=rows[i-1] if i else None
            tied=prev and r['rank']==prev['rank'] and r['pts']==prev['pts'] and r['gd']==prev['gd']
            if (r['rank']!=i+1 and not tied) or (prev and r['pts']>prev['pts']):
                raise ValueError('Invalid standings order or rank')
        for r in rows:
            name=r['team'].strip().casefold()
            if not name or name in names:
                raise ValueError('Missing or duplicate team')
            names.add(name)
            for k in STAT_KEYS:
                number(r[k])
            if min(r[k] for k in ('p','w','d','l','gf','ga'))<0 or r['p']!=r['w']+r['d']+r['l'] or r['gd']!=r['gf']-r['ga'] or r['pts']>3*r['w']+r['d']:
                raise ValueError('Inconsistent statistics')
    return table

def espn_table(raw, sizes, old=None):
    groups=[]
    seasons=[]
    def visit(node):
        standing=node.get('standings',{})
        entries=standing.get('entries',[])
        if entries:
            rows=[]
            for index,e in enumerate(entries):
                stats={s['name']:s['value'] for s in e['stats'] if 'value' in s}
                r={k:number(stats[val]) for k,val in STAT_KEYS.items() if k!='rank'}
                r['rank']=number(stats.get('rank', index+1))
                r['team']=e['team']['displayName']
                rows.append(r)
            rows.sort(key=lambda r:r['rank'])
            groups.append({'name':node.get('name') or standing.get('displayName') or 'Standings','rows':rows})
            seasons.append(standing.get('season'))
        for child in node.get('children',[]):
            visit(child)
    visit(raw)
    if not groups or any(not isinstance(s,int) for s in seasons):
        raise ValueError('No dated standings')
    year=max(seasons)
    if old and int(re.search(r'\d{4}',old['season']).group())>year:
        raise ValueError('Source returned an older season')
    new={'source':'ESPN','season':str(year) if sizes==[4]*12 else f'{year}/{str(year+1)[-2:]}','checkedAt':now(),'groups':groups}
    validate_table(new,sizes)
    # A provider may expose next-season blank standings or a corrupted partial table.
    # Retain the published season until legitimate games actually appear.
    if old and year>int(re.search(r'\d{4}',old['season']).group()) and not any(r['p'] for g in groups for r in g['rows']):
        raise ValueError('Next season has not started')
    if old and year==int(re.search(r'\d{4}',old['season']).group()):
        if sum(r['p'] for g in groups for r in g['rows']) < sum(r['p'] for g in old['groups'] for r in g['rows']):
            raise ValueError('Match count regressed')
    return new

SKY = {'eng.1':'premier-league','eng.2':'championship','esp.1':'la-liga','ger.1':'bundesliga',
       'ita.1':'serie-a','fra.1':'ligue-1','ned.1':'eredivisie','uefa.champions':'champions-league',
       'uefa.europa':'europa-league','eng.w.1':'womens-super-league'}

class HTMLTables(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables=[];self.table=None;self.row=None;self.cell=None;self.text=[];self.skip=0
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style'):self.skip+=1
        if tag=='table':self.table=[]
        if tag=='tr' and self.table is not None:self.row=[]
        if tag in ('td','th') and self.row is not None:self.cell=[]
    def handle_data(self,data):
        if self.skip:return
        self.text.append(data)
        if self.cell is not None:self.cell.append(data)
    def handle_endtag(self,tag):
        if tag in ('script','style'):self.skip=max(0,self.skip-1)
        if tag in ('td','th') and self.cell is not None:
            self.row.append(' '.join(' '.join(self.cell).split()));self.cell=None
        if tag=='tr' and self.row is not None:
            self.table.append(self.row);self.row=None
        if tag=='table' and self.table is not None:
            self.tables.append(self.table);self.table=None

def sky_table(html, sizes, old):
    if not old:raise ValueError('Fallback requires an established season')
    page=HTMLTables();page.feed(html)
    groups=[]
    for cells in page.tables:
        rows=[]
        for row in cells:
            if len(row)<10 or not re.fullmatch(r'\d+',row[0]):continue
            vals=[int(v.replace('−','-')) for v in row[2:10]]
            r=dict(zip(('p','w','d','l','gf','ga','gd','pts'),vals))
            r.update(rank=int(row[0]),team=row[1].strip().lstrip('*').strip())
            rows.append(r)
        if len(rows)==sizes[0]:groups.append({'name':'Standings','rows':rows})
    table={'source':'Sky Sports','season':old['season'],'checkedAt':now(),'groups':groups}
    validate_table(table,sizes)
    if sum(r['p'] for g in groups for r in g['rows'])<sum(r['p'] for g in old['groups'] for r in g['rows']):
        raise ValueError('Fallback match count regressed')
    return table

def refresh_table(item, existing):
    league,(key,sizes)=item
    old=existing.get(key)
    try:
        table=espn_table(json.loads(get(f'https://site.api.espn.com/apis/v2/sports/soccer/{league}/standings')),sizes,old)
        return key,table
    except Exception as exc:
        print(f'{key}: {type(exc).__name__}: {exc}')
        if league in SKY:
            try:
                return key,sky_table(get(f'https://www.skysports.com/{SKY[league]}-table'),sizes,old)
            except Exception as fallback_exc:
                print(f'{key} fallback: {type(fallback_exc).__name__}: {fallback_exc}')
        if old:
            old=dict(old,stale=True)
        return key,old

def norm(s):
    return re.sub(r'[^a-z0-9]','',unicodedata.normalize('NFKD',s).lower())

def validate_seed(seed):
    if len(seed['matches'])!=64:
        raise ValueError('Worlds draw needs all 64 opening matches')
    names=[norm(p) for m in seed['matches'] for p in m['players']]
    if len(names)!=128 or len(set(names))!=128 or not all(names):
        raise ValueError('Duplicate or missing draw participants')
    return seed

def pair_key(players):
    return tuple(sorted(norm(p) for p in players))

def result_index(results):
    return {pair_key(r['players']):r for r in results}

def advance(seed, results):
    """Return all bracket matches with only confirmed winners advancing."""
    known=result_index(results)
    slots=[m['players'] for m in seed['matches']]
    rounds=[]
    for threshold in WINS:
        matches=[]
        for players in slots:
            winner=None
            if all(players):
                r=known.get(pair_key(players))
                if r:
                    scores=[r['scores'][[norm(p) for p in r['players']].index(norm(p))] for p in players]
                    if all(type(a)==int and a>=0 for a in scores) and max(scores)==threshold and min(scores)<threshold:
                        winner=players[0] if scores[0]>scores[1] else players[1]
            matches.append((players,winner))
        rounds.append(matches)
        slots=[[matches[i][1],matches[i+1][1]] for i in range(0,len(matches)-1,2)]
    return rounds

class VisibleText(HTMLParser):
    """Extract visible page words and individual links, excluding scripts and styles."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip=0; self.links=[]; self.text=[]; self.anchor=None
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style'): self.skip+=1
        if tag=='a': self.anchor=[]
    def handle_endtag(self,tag):
        if tag in ('script','style'): self.skip=max(0,self.skip-1)
        if tag=='a' and self.anchor is not None:
            self.links.append(' '.join(self.anchor));self.anchor=None
    def handle_data(self,data):
        if self.skip:return
        self.text.append(data)
        if self.anchor is not None:self.anchor.append(data)

def result_candidates(html, seed, old_results):
    parser=VisibleText();parser.feed(html)
    if not re.search(r'2026\s*[/–-]\s*(?:20)?27',' '.join(parser.text),re.I):
        raise ValueError('Draw season could not be verified')
    # Parse score lines with both exact names inside a single anchor; do not
    # infer scores from fixture sessions or neighbouring unrelated text.
    def clean(s):
        return ' '.join(unicodedata.normalize('NFKD',s).encode('ascii','ignore').decode().split()).lower()
    links=[clean(s) for s in parser.links]
    known=result_index(old_results)
    recognized=0
    for round_index in range(7):
        matches=advance(seed,list(known.values()))[round_index]
        target=WINS[round_index]
        for players,winner in matches:
            if not all(players): continue
            a,b=(re.escape(clean(p)) for p in players)
            # Bracket card markup: [seed] name score [seed] name score.
            pattern=re.compile(r'^(?:\d{1,2}\s+)?'+a+r'\s+(\d)\s+(?:\d{1,2}\s+)?'+b+r'\s+(\d)$')
            reverse=re.compile(r'^(?:\d{1,2}\s+)?'+b+r'\s+(\d)\s+(?:\d{1,2}\s+)?'+a+r'\s+(\d)$')
            scores=set()
            for line in links:
                m=pattern.fullmatch(line)
                if m:scores.add(tuple(map(int,m.groups())))
                m=reverse.fullmatch(line)
                if m:scores.add(tuple(reversed(tuple(map(int,m.groups())))))
            scores={s for s in scores if max(s)==target and min(s)<target}
            if len(scores)==1:
                recognized+=1
                score=list(scores.pop())
                if not winner:
                    known[pair_key(players)]={'players':players,'scores':score}
                else:
                    prior=known[pair_key(players)]
                    prior_score=[prior['scores'][[norm(p) for p in prior['players']].index(norm(p))] for p in players]
                    if prior_score!=score: raise ValueError('Conflicting confirmed darts result')
            elif len(scores)>1: raise ValueError('Conflicting darts scores on source')
    if recognized<min(16,len(old_results)):
        raise ValueError('Draw result markup or coverage changed')
    return list(known.values())

def merge_draw_results(seed, previous):
    seed=validate_seed(seed)
    old=previous if previous and previous.get('season')==seed['season'] else seed
    # Curated corrections/additions in the seed take precedence over older cached results.
    known=result_index(old.get('results',[]));known.update(result_index(seed.get('results',[])))
    out=dict(seed,results=list(known.values()),checkedAt=max(old.get('checkedAt',seed['checkedAt']),seed['checkedAt']))
    if old.get('stale'):
        out['stale']=True
    # Retain source metadata for published results, including cached scores.
    out['source']=old.get('source',seed.get('source'))
    return out

def refresh_draw(seed, previous):
    out=merge_draw_results(seed,previous)
    try:
        results=result_candidates(get(DAVES_DRAW),seed,out['results'])
        out.update(results=results,checkedAt=now(),source='PDC official draw; Dave.Sport results')
        out.pop('stale',None)
    except Exception as exc:
        print(f'Darts: {type(exc).__name__}: {exc}')
        out['stale']=True
    return out

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',type=pathlib.Path,default=DATA)
    args=parser.parse_args()
    prior=json.loads(DATA.read_text()) if DATA.exists() else {'tables':{}}
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        tables=dict(pool.map(lambda item:refresh_table(item,prior.get('tables',{})),LEAGUES.items()))
    tables={k:v for k,v in tables.items() if v}
    draw=refresh_draw(json.loads(DRAW.read_text()),prior.get('darts'))
    data={'schemaVersion':1,'tables':tables,'darts':draw}
    args.output.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
    print(f'Published {len(tables)} tables; {sum(m[1] is not None for r in advance(draw,draw["results"]) for m in r)} confirmed darts matches')
if __name__=='__main__': main()
