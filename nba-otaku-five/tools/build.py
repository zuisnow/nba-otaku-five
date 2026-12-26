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
# 表彰（MVP・DPOY・新人王・シックスマン・MIP）、オールNBA、オールディフェンス
import os
aw = collections.defaultdict(collections.Counter)
R1 = [r for r in rd('Player Award Shares.csv') if r['winner'].upper() == 'TRUE' and r['award'][:3] in ('nba','baa')]
R2 = [r for r in rd('End of Season Teams.csv') if r['lg'] == 'NBA' and r['type'] in ('All-NBA','All-Defense')]
for r in R1: aw[r['player_id']][r['award'].replace('baa','nba')] += 1
for r in R2: aw[r['player_id']][r['type']] += 1
newest = {'s': max(int(r['season']) for r in R1), 't': max(int(r['season']) for r in R2)}
EXTRA = json.load(open(os.path.join(os.path.dirname(CUR), 'awards_extra.json'), encoding='utf-8'))
extra_aw = [(k, n) for y, d in EXTRA.items() if y.isdigit() for k, ns in d.items() if int(y) > newest['s' if k.startswith('nba') else 't'] for n in ns]
FMVP = 'Jerry West,Willis Reed,Kareem Abdul-Jabbar,Wilt Chamberlain,Willis Reed,John Havlicek,Rick Barry,Jo Jo White,Bill Walton,Wes Unseld,Dennis Johnson'.split(',')
FMVP += [f[4] for f in json.load(open(os.path.join(os.path.dirname(OUT) or '.', 'study.json'), encoding='utf-8'))['finals']]
draft = {}
for r in rd('Draft Pick History.csv'):
    if r['lg'] not in ('NBA','BAA'): continue
    pid, y = r['player_id'], int(r['season'])
    if pid not in draft or y < draft[pid][1]:
        draft[pid] = (int(r['overall_pick']) if r['overall_pick'] not in ('NA','') else -2, y, FR.get(r['tm'], ''))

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

dunks = collections.Counter()
for r in rd('Player Shooting.csv'):
    if r['lg'] == 'NBA' and (r['team'].endswith('TM') or r['team'] == 'TOT' or (r['player_id'], r['season']) not in agg_seen): dunks[r['player_id']] += int(num(r['num_of_dunks']) or 0)
first1 = collections.Counter(r['player_id'] for r in R2 if r['type'] == 'All-NBA' and r['number_tm'] == '1st')
def yrs(l):  # [1997,1998,2004] -> 1997-1998+2004
    o = []
    for y in sorted(set(l)):
        if o and o[-1][1] == y - 1: o[-1][1] = y
        else: o.append([y, y])
    return '+'.join(f'{a}-{b}' if a != b else str(a) for a, b in o)
SEASON = max(y for ss in seasons.values() for y in ss)  # いま進行中（または直近）のシーズン
players = []
byname = collections.defaultdict(list)
import os as _os
MOVES = {}
for l in open(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), 'moves.txt'), encoding='utf-8'):
    if '|' in l and not l.startswith('#'): a, b, c = l.strip().split('|'); MOVES[a] = (b, int(c))
# シーズンごとの実績点（球団別カードのランク用）
SPT = collections.Counter()
for r in rd('All-Star Selections.csv'):
    if r['lg'] in ('NBA', 'BAA'): SPT[(r['player_id'], int(r['season']))] += 3
for r in R1: SPT[(r['player_id'], int(r['season']))] += {'nba mvp': 12, 'nba dpoy': 4, 'nba roy': 2, 'nba smoy': 2}.get(r['award'], 0)
for r in R2:
    if r['type'] == 'All-NBA': SPT[(r['player_id'], int(r['season']))] += 2
for pid, ss in seasons.items():
    ci = info.get(pid, {})
    name = ci.get('player') or next(iter(ss.values()))[0]['player']
    G = {k: 0.0 for k in ('g','pts','trb','ast','stl','blk')}; gw = {k: 0.0 for k in ('trb','ast','stl','blk')}
    teams, rings, est = [], 0, False
    X = collections.Counter(); best = 0.0; last_tm = ''; stint = {}; now = 0; sz = 0
    for y in sorted(ss):
        rows = ss[y]
        agg = [r for r in rows if r['team'].endswith('TM') or r['team'] == 'TOT']
        use = agg[0] if agg else rows[0]
        g = num(use['g']) or 0
        for k in ('fg','fga','x3p','x3pa','ft','fta','pf','trp_dbl'): X[k] += num(use[k]) or 0
        if g >= 20: best = max(best, (num(use['pts']) or 0) / g)
        G['g'] += g; G['pts'] += num(use['pts']) or 0
        for k in gw:
            v = num(use[k])
            if v is None:
                if k in ('stl','blk'): est = True
                continue
            G[k] += v; gw[k] += g
        tms = [r['team'] for r in rows if not (r['team'].endswith('TM') or r['team'] == 'TOT')]
        if tms: last_tm = FR.get(tms[-1], '')
        if y == SEASON and g >= 3: now = round((num(use['pts']) or 0) / g, 1)
        if y == SEASON and g >= 1: sz = [int(g)] + [int(num(use[k]) or 0) for k in ('pts','trb','ast','stl','blk','x3p','ft','fta','tov','mp')]
        for r in rows:
            f = FR.get(r['team'])
            if f:
                q = stint.setdefault(f, [[], 0, 0, 0, 0, 0]); q[0].append(y)
                for i, k in enumerate(('g', 'pts', 'trb', 'ast')): q[i+1] += int(num(r[k]) or 0)
                if r is rows[-1] or len(rows) == 1: q[5] += SPT[(pid, y)]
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
    mv = MOVES.get(pid)
    if mv and mv[1] == SEASON and mv[0] == '' and cur: cur = ''          # 解雇されて所属なし
    elif mv and mv[1] == SEASON and mv[0] and mv[0] != cur and SEASON not in stint.get(mv[0], [[]])[0]:
        cur = last_tm = mv[0]; stint.setdefault(cur, [[], 0, 0, 0, 0, 0])[0].append(SEASON)
        if cur not in teams: teams.append(cur)
    ht = ci.get('ht_in_in'); ht = int(float(ht)) if ht not in (None, '', 'NA') else 78
    pk, dy, dt = draft.get(pid, (0, None, ''))
    first = min(ss)
    if dy is None: dy = first - 1
    ps, pp = positions(pid, ss, ci.get('pos') or '')
    p = {'id': pid, 'en': name, 'ja': '', 'ht': ht, 'ppg': ppg, 'rpg': pg('trb'), 'apg': pg('ast'), 'spg': spg, 'bpg': bpg,
         'est': 1 if est else 0, 'rg': rings, 'as': allstar.get(pid, 0), 'pk': pk, 'yr': dy, 'tm': teams, 'cur': cur,
         'ps': ps, 'pp': pp, 'g': int(G['g']), 'from': first, 'to': last}
    A = aw[pid]; bd = ci.get('birth_date') or ''
    p.update(wt=int(num(ci.get('wt')) or 0), bd='' if bd == 'NA' else bd, col='' if (ci.get('colleges') or 'NA') == 'NA' else ci['colleges'].split(',')[-1].strip(), hof=1 if ci.get('hof') == 'TRUE' else 0,
      pts=int(G['pts']), reb=int(G['trb']), ast=int(G['ast']), tpm=int(X['x3p']), td=int(X['trp_dbl']),
      ftp=round(X['ft']/X['fta']*100, 1) if X['fta'] >= 100 else 0, tpp=round(X['x3p']/X['x3pa']*100, 1) if X['x3pa'] >= 100 else 0,
      miss=int(X['fga']-X['fg']), mft=int(X['fta']-X['ft']), pf=int(X['pf']), hi=round(best, 1), ns=len(ss),
      mvp=A['nba mvp'], fmvp=0, dpoy=A['nba dpoy'], roy=A['nba roy'], smoy=A['nba smoy'], mip=A['nba mip'], an=A['All-NBA'], ad=A['All-Defense'], last=last_tm, dt=dt, dk=dunks[pid], a1=first1[pid], np=now, sz=sz, sn='|'.join(f'{t}:{yrs(l[0])}:' + ':'.join(map(str, l[1:])) for t, l in stint.items()))
    players.append(p); byname[key(name)].append(p)

def star(name): return max(byname[key(name)], key=lambda p: (p['as'], p['g']))
for y, d in EXTRA.items():   # オールNBAは選出順に書いてあるので、先頭5人が1stチーム
    if y.isdigit() and int(y) > newest['t']:
        for n in d.get('All-NBA', [])[:5]: star(n)['a1'] += 1
for k, n in extra_aw: star(n)[{'nba mvp':'mvp','nba dpoy':'dpoy','nba roy':'roy','nba smoy':'smoy','nba mip':'mip','All-NBA':'an','All-Defense':'ad'}[k]] += 1
for n in FMVP: star(n)['fmvp'] += 1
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
for k, ja in kana_extra.items():   # 同姓同名は、現役がいれば現役、いなければいちばん試合数の多い選手に付ける
    c = [p for p in byname.get(k, []) if not p['ja']]
    now = [p for p in c if p['cur'] or p['to'] >= SEASON - 2]
    if c and not (not now and any(p['ja'] for p in byname[k])): max(now or c, key=lambda p: p['g'])['ja'] = ja
# 残りの選手は、名前と名字の部品（既存のカタカナ名＋kana_parts.txt）から組み立てる
import os, re
FP, LP = collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter)
SUF = ('Jr.', 'Sr.', 'II', 'III', 'IV')
for p in players:
    if not p['ja']: continue
    e = [w for w in p['en'].split(' ') if w not in SUF]; k = re.sub(r'(Jr\.|Sr\.|III|II|IV|（.*）)$', '', p['ja']).split('・')
    if len(e) == len(k) == 2: FP[e[0]][k[0]] += 1; LP[e[1]][k[1]] += 1
pf = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'kana_parts.txt')
for l in open(pf, encoding='utf-8'):
    t, e, k = l.rstrip('\n').split('|'); (FP if t == 'F' else LP)[e][k] += 1000
top = lambda c: c.most_common(1)[0][0]
for p in players:
    if p['ja']: continue
    w = p['en'].split(' '); s = w.pop() if w[-1] in SUF else ''
    if len(w) == 2 and w[0] in FP and (w[1] in LP or w[1] in FP):
        p['ja'] = top(FP[w[0]]) + '・' + top(LP[w[1]] if w[1] in LP else FP[w[1]]) + s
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
FIELDS = ['en','ja','ht','ppg','rpg','apg','spg','bpg','est','rg','as','pk','yr','tm','cur','g','from','to','id','ps','pp','wt','bd','col','hof','pts','reb','ast','tpm','td','ftp','tpp','miss','mft','pf','hi','ns','mvp','fmvp','dpoy','roy','smoy','mip','an','ad','last','dt','dk','a1','np','sn','sz']
with open(OUT, 'w', encoding='utf-8') as f:
    f.write('[\n' + ',\n'.join(json.dumps([p[k] if k != 'tm' else ','.join(p['tm']) for k in FIELDS], ensure_ascii=False) for p in players) + '\n]\n')
