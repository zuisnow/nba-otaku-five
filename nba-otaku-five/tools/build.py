"""Build players.json for NBA OTAKU FIVE from Basketball-Reference CSVs.
Usage: python3 -I build.py RAW_DIR CURATED_TXT KANA_TXT OUT_JSON
"""
import csv, sys, json, unicodedata, collections

RAW, CUR, KANA, OUT = sys.argv[1:5]
def rd(n): return list(csv.DictReader(open(f'{RAW}/{n}', encoding='utf-8')))
def strip(s): return ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')
def key(s): return ''.join(ch for ch in strip(s).lower() if ch.isalnum())
def num(x):
    try: return float(x)
    except: return None

FR = {}
for code, abbs in {
 'ATL':'TRI MLH STL ATL','BOS':'BOS','BKN':'NYN NJN BRK','CHA':'CHH CHA CHO','CHI':'CHI','CLE':'CLE','DAL':'DAL','DEN':'DEN',
 'DET':'FTW DET','GSW':'PHW SFW GSW','HOU':'SDR HOU','IND':'IND','LAC':'BUF SDC LAC','LAL':'MNL LAL','MEM':'VAN MEM','MIA':'MIA',
 'MIL':'MIL','MIN':'MIN','NOP':'NOH NOK NOP','NYK':'NYK','OKC':'SEA OKC','ORL':'ORL','PHI':'SYR PHI','PHX':'PHO','POR':'POR',
 'SAC':'ROC CIN KCO KCK SAC','SAS':'SAS','TOR':'TOR','UTA':'NOJ UTA','WAS':'CHP CHZ BAL CAP WSB WAS'}.items():
    for a in abbs.split(): FR[a] = code

# 優勝球団（シーズン終了年: 略称）。毎年6月に新しい年を1つ足す
CHAMP = {1947:'PHW',1948:'BLB',1949:'MNL',1950:'MNL',1951:'ROC',1952:'MNL',1953:'MNL',1954:'MNL',1955:'SYR',1956:'PHW',1957:'BOS',1958:'STL',
 1967:'PHI',1970:'NYK',1971:'MIL',1972:'LAL',1973:'NYK',1974:'BOS',1975:'GSW',1976:'BOS',1977:'POR',1978:'WSB',1979:'SEA',1980:'LAL',
 1981:'BOS',1982:'LAL',1983:'PHI',1984:'BOS',1985:'LAL',1986:'BOS',1987:'LAL',1988:'LAL',1989:'DET',1990:'DET',1994:'HOU',1995:'HOU',
 1999:'SAS',2003:'SAS',2004:'DET',2005:'SAS',2006:'MIA',2007:'SAS',2008:'BOS',2009:'LAL',2010:'LAL',2011:'DAL',2012:'MIA',2013:'MIA',
 2014:'SAS',2015:'GSW',2016:'CLE',2017:'GSW',2018:'GSW',2019:'TOR',2020:'LAL',2021:'MIL',2022:'GSW',2023:'DEN',2024:'BOS',2025:'OKC',2026:'NYK'}
for y in list(range(1959,1967))+[1968,1969]: CHAMP[y]='BOS'
for y in [1991,1992,1993,1996,1997,1998]: CHAMP[y]='CHI'
for y in [2000,2001,2002]: CHAMP[y]='LAL'

info = {r['player_id']: r for r in rd('Player Career Info.csv')}
tot = [r for r in rd('Player Totals.csv') if r['lg'] in ('NBA','BAA')]
seasons = collections.defaultdict(lambda: collections.defaultdict(list))  # pid -> season -> rows (chronological)
for r in tot: seasons[r['player_id']][int(r['season'])].append(r)

allstar = collections.Counter(r['player_id'] for r in rd('All-Star Selections.csv') if r['lg'] == 'NBA')
draft = {}
for r in rd('Draft Pick History.csv'):
    if r['lg'] not in ('NBA','BAA'): continue
    pid, y = r['player_id'], int(r['season'])
    if pid not in draft or y < draft[pid][1]:
        draft[pid] = (int(r['overall_pick']) if r['overall_pick'] not in ('NA','') else -2, y)

# 出場ポジション（bit 1=PG 2=SG 4=SF 8=PF 16=C）
#  - 各シーズンの登録ポジション（全年代）
#  - 1997年以降はポジション別の出場時間も見る：どこかのシーズンで10%以上かつ50分以上、または通算で5%以上なら「経験あり」
#  - 昔の選手で記録が少ない場合は、通算の区分（G-F、F-C など）で補う
POS = ['PG','SG','SF','PF','C']; BIT = {k: 1 << i for i, k in enumerate(POS)}
pbp = collections.defaultdict(lambda: [0.0]*5); szn = collections.defaultdict(int)
pbprows = [r for r in rd('Player Play By Play.csv') if r['lg'] == 'NBA']
agg_seen = {(r['player_id'], r['season']) for r in pbprows if r['team'].endswith('TM') or r['team'] == 'TOT'}
for r in pbprows:
    if (r['player_id'], r['season']) in agg_seen and not (r['team'].endswith('TM') or r['team'] == 'TOT'): continue
    for i, k in enumerate(('pg','sg','sf','pf','c')):
        pc = num(r[k+'_percent']) or 0; mn = (num(r['mp']) or 0) * pc / 100
        pbp[r['player_id']][i] += mn
        if pc >= 10 and mn >= 50: szn[r['player_id']] |= 1 << i
def positions(pid, ss, cpos):
    m = 0; main = collections.Counter()
    for rows in ss.values():
        for r in rows:
            for x in r['pos'].split('-'):
                if x in BIT: m |= BIT[x]; main[POS.index(x)] += num(r['g']) or 0
    mins = pbp.get(pid)
    if mins:
        t = sum(mins)
        if min(ss) >= 1997 and t: main = collections.Counter(dict(enumerate(mins)))
        for i, v in enumerate(mins):
            if t and v >= t * .05: m |= 1 << i
        m |= szn[pid]
    old = min(ss) < 1997
    parts = [x for x in cpos.split('-') if x in ('G','F','C')]
    if not m:
        for x in parts or ['F']: m |= {'G': 3, 'F': 12, 'C': 16}[x]
    elif old and len(parts) > 1:
        if 'G' in parts and not m & 3: m |= 2
        if 'F' in parts and not m & 12: m |= 8 if 'C' in parts else 4
        if 'C' in parts and not m & 16: m |= 16
    best = max((i for i in range(5) if m >> i & 1), key=lambda i: main[i])
    return m, best

# curated: ja|en|ht|p/r/a/s/b|rings|as|pick|yr|teams|cur
curated = []
for l in open(CUR, encoding='utf-8').read().strip().split('\n'):
    a = l.split('|'); s = list(map(float, a[3].split('/')))
    curated.append({'ja': a[0], 'en': a[1], 'yr': int(a[7]), 'spg': s[3], 'bpg': s[4], 'cur': a[9]})
kana_extra = {}
for l in open(KANA, encoding='utf-8').read().strip().split('\n'):
    if '|' in l:
        en, ja = l.split('|', 1); kana_extra[key(en)] = ja.strip()

SEASON = max(y for ss in seasons.values() for y in ss)  # いま進行中（または直近）のシーズン
players = []
byname = collections.defaultdict(list)
for pid, ss in seasons.items():
    ci = info.get(pid, {})
    name = ci.get('player') or next(iter(ss.values()))[0]['player']
    G = {k: 0.0 for k in ('g','pts','trb','ast','stl','blk')}; gw = {k: 0.0 for k in ('trb','ast','stl','blk')}
    teams, rings, est = [], 0, False
    for y in sorted(ss):
        rows = ss[y]
        agg = [r for r in rows if r['team'].endswith('TM') or r['team'] == 'TOT']
        use = agg[0] if agg else rows[0]
        g = num(use['g']) or 0
        G['g'] += g; G['pts'] += num(use['pts']) or 0
        for k in gw:
            v = num(use[k])
            if v is None:
                if k in ('stl','blk'): est = True
                continue
            G[k] += v; gw[k] += g
        tms = [r['team'] for r in rows if not (r['team'].endswith('TM') or r['team'] == 'TOT')]
        for t in tms:
            f = FR.get(t)
            if f and f not in teams: teams.append(f)
        if tms and CHAMP.get(y) == tms[-1]: rings += 1
    g = G['g'] or 1
    pg = lambda k: round(G[k] / gw[k], 1) if gw[k] else 0.0
    ppg = round(G['pts'] / g, 1)
    pos = (ci.get('pos') or 'F')[:1]
    spg, bpg = pg('stl'), pg('blk')
    if est and gw['stl'] < G['g'] * 0.5:  # mostly pre-1974: estimate from position
        spg = {'G': 1.2, 'F': 0.9, 'C': 0.7}.get(pos, 0.9); bpg = {'G': 0.15, 'F': 0.5, 'C': 1.5}.get(pos, 0.5)
    last = max(ss); lastrows = [r for r in ss[last] if not (r['team'].endswith('TM') or r['team'] == 'TOT')]
    cur = FR.get(lastrows[-1]['team'], '') if last == SEASON and lastrows else ''
    ht = ci.get('ht_in_in'); ht = int(float(ht)) if ht not in (None, '', 'NA') else 78
    pk, dy = draft.get(pid, (0, None))
    first = min(ss)
    if dy is None: dy = first - 1
    ps, pp = positions(pid, ss, ci.get('pos') or '')
    p = {'id': pid, 'en': name, 'ja': '', 'ht': ht, 'ppg': ppg, 'rpg': pg('trb'), 'apg': pg('ast'), 'spg': spg, 'bpg': bpg,
         'est': 1 if est else 0, 'rg': rings, 'as': allstar.get(pid, 0), 'pk': pk, 'yr': dy, 'tm': teams, 'cur': cur,
         'ps': ps, 'pp': pp, 'g': int(G['g']), 'from': first, 'to': last}
    players.append(p); byname[key(name)].append(p)

# attach curated japanese names (+ estimated STL/BLK and current team when the season feed has none yet)
alias = {'camjohnson': 'cameronjohnson', 'pennyhardaway': 'anferneehardaway', 'natearchibald': 'tinyarchibald'}
miss = []
for c in curated:
    k = alias.get(key(c['en']), key(c['en']))
    cands = byname.get(k, [])
    if not cands:
        miss.append(c['en']); continue
    p = min(cands, key=lambda p: abs(p['yr'] - c['yr']) + (0 if not p['ja'] else 99))
    p['ja'] = c['ja']
    if p['est']: p['spg'], p['bpg'] = c['spg'], c['bpg']
    if SEASON == 2027 and not p['cur'] and c['cur'] and p['to'] >= 2026:  # 2026-27だけの補完
        p['cur'] = c['cur']
        if c['cur'] not in p['tm']: p['tm'].append(c['cur'])
for k, ja in kana_extra.items():
    for p in byname.get(k, []):
        if not p['ja'] and (p['cur'] or p['to'] >= 2025): p['ja'] = ja
print('curated unmatched:', miss, file=sys.stderr)
print('players', len(players), 'with ja', sum(1 for p in players if p['ja']), 'active', sum(1 for p in players if p['cur']), file=sys.stderr)
print('active without ja:', file=sys.stderr)
for p in sorted(players, key=lambda p: -p['g']):
    if p['cur'] and not p['ja']: print(f"{p['en']}|", file=sys.stderr)

# おかしなデータで上書きしないための安全確認
active = sum(1 for p in players if p['cur'])
if len(players) < 5100 or active < 350:
    sys.exit(f'データが少なすぎるので中止: 全{len(players)}人 / 現役{active}人')
players.sort(key=lambda p: (-p['g'], p['id']))
FIELDS = ['en','ja','ht','ppg','rpg','apg','spg','bpg','est','rg','as','pk','yr','tm','cur','g','from','to','id','ps','pp']
with open(OUT, 'w', encoding='utf-8') as f:
    f.write('[\n' + ',\n'.join(json.dumps([p[k] if k != 'tm' else ','.join(p['tm']) for k in FIELDS], ensure_ascii=False) for p in players) + '\n]\n')
