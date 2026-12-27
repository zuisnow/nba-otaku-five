"""試合用の能力（public/attr.json）を作る。使い方: python3 tools/attr.py tools/raw public/attr.json
どの数字も記録から計算する。同じ時代の選手とくらべた偏差で出し、出場時間の多い上位6シーズンを重く見る。
順番: 3P ミドル ゴール下 ハンドル パス IQ スピード フィジカル 外の守備 リム守備 リバウンド | 3P比率 ミドル比率 ゴール下比率"""
import csv,sys,json,collections,math
R,OUT=sys.argv[1],sys.argv[2]
f=lambda x:None if x in('','NA',None) else float(x)
rd=lambda n:csv.DictReader(open(f'{R}/{n}.csv',encoding='utf-8'))
INF={r['player_id']:r for r in rd('Player Career Info')}
def one(n):   # 移籍した年は合計の行だけ使う
    S={}
    for r in rd(n):
        if r['lg'] not in('NBA','BAA'):continue
        k=(r['player_id'],int(r['season']))
        if k not in S or f(r['g'])>f(S[k]['g']):S[k]=r
    return S
T,A,SH=one('Player Totals'),one('Advanced'),one('Player Shooting')
allD=collections.Counter()
for r in rd('End of Season Teams'):
    if 'Def' in r['type']:allD[r['player_id']]+=2 if r['number_tm']=='1st' else 1
P=collections.defaultdict(list)
for k,t in T.items():
    a=A.get(k);mp=f(t['mp']) or f(t['g'])*20
    if not a or f(t['g'])<5:continue
    s=SH.get(k);g=f(t['g']);x=dict(mp=mp,y=k[1],g=g)
    fga,fta,ftm=f(t['fga']) or 0,f(t['fta']) or 0,f(t['ft']) or 0;pa=f(t.get('x3pa'));pm=f(t.get('x3p'))
    x['fga']=fga;x['fta']=fta;x['ftm']=ftm;x['pa']=pa or 0;x['pm']=pm or 0;x['has3']=k[1]>=1980;x['fgm']=f(t['fg']) or 0;x['pts']=f(t['pts']) or 0
    for c in('ast_percent','tov_percent','usg_percent','stl_percent','blk_percent','trb_percent','obpm','dbpm','ws_48','ts_percent','f_tr','orb_percent'):x[c]=f(a.get(c))
    x['ast36']=(f(t['ast']) or 0)/mp*36;x['trb36']=(f(t['trb']) or 0)/mp*36;x['dws']=(f(a['dws']) or 0)/mp*1500
    if s and fga>=20:
        q=lambda c:f(s.get(c)) or 0
        x['z']=(q('percent_fga_from_x0_3_range')+.55*q('percent_fga_from_x3_10_range'),.45*q('percent_fga_from_x3_10_range')+q('percent_fga_from_x10_16_range')+q('percent_fga_from_x16_3p_range'),q('percent_fga_from_x3p_range'));x['rfg']=f(s.get('fg_percent_from_x0_3_range'));x['mfg']=f(s.get('fg_percent_from_x10_16_range'));x['lfg']=f(s.get('fg_percent_from_x16_3p_range'));x['dk']=f(s.get('percent_dunks_of_fga')) or 0
    P[k[0]].append(x)
# 時代ごとの平均とばらつき
YR=collections.defaultdict(lambda:collections.defaultdict(list))
KEY=('ast_percent','tov_percent','usg_percent','stl_percent','blk_percent','trb_percent','obpm','dbpm','ws_48','ts_percent','f_tr','ast36','trb36','dws','rfg','mfg','lfg')
for l in P.values():
    for x in l:
        if x['mp']>=800:
            for c in KEY:
                if x.get(c) is not None:YR[x['y']][c].append(x[c])
ST={}
def st(y,c):
    if (y,c) not in ST:
        v=[z for d in(-1,0,1) for z in YR[y+d].get(c,[])] if y in YR else []
        if len(v)<25:ST[y,c]=None
        else:m=sum(v)/len(v);ST[y,c]=(m,(sum((z-m)**2 for z in v)/len(v))**.5 or 1)
    return ST[y,c]
def zz(l,c,d=0.):
    n=w=0
    for x in l:
        s=st(x['y'],c)
        if x.get(c) is None or not s:continue
        k=x['mp']*(1 if x['mp']>400 else .5);n+=k*max(-2.8,min(3.6,(x[c]-s[0])/s[1]));w+=k
    return n/(w+500) if w else d   # 出場の少ない選手は平均に寄せる
cl=lambda v,a=25,b=99:int(round(max(a,min(b,v if v<84 else 84+15.4*math.tanh((v-84)/21)))))
rt=lambda z,m=64,k=12.5:m+k*z
O={};NM={}
for pid,l0 in P.items():
    i=INF.get(pid)
    if not i:continue
    l=sorted(l0,key=lambda x:-x['mp']*(1+.02*(x['obpm'] or 0)))[:6];ht=f(i['ht_in_in']) or 78;wt=f(i['wt']) or 215;pos=i['pos'];big=max(0,min(1,(ht-76)/8))
    G=sum(x['g'] for x in l0);S=lambda c:sum(x[c] for x in l);ftp=(S('ftm')+15*.74)/(S('fta')+15);yrs=len(l0)
    p3=[x for x in l0 if x['has3']];a3=sum(x['pa'] for x in p3);m3=sum(x['pm'] for x in p3);tr=sum(x['mp'] for x in p3)
    z=lambda c,d=0.:zz(l,c,d)
    if a3>=60:v=(m3+45*.325)/(a3+45);vol=a3/max(tr,1)*36;s3=57+(v-.335)*520+min(16,vol*2.6)-7+(ftp-.76)*22
    else:s3=(34 if a3>10 or p3 else 38)+(ftp-.70)*95-big*8
    s3=min(s3,99);r1=[(x['mfg'],x['mp']) for x in l if x.get('mfg')];mz=.5*z('mfg')+.5*z('lfg') if r1 else .25*z('ts_percent')
    mid=60+(ftp-.75)*72+8*mz+5*z('usg_percent')
    rim=60+(9*z('rfg') if any(x.get('rfg') for x in l) else 6*z('ts_percent'))+5*z('f_tr')+3.5*z('usg_percent')+big*7+min(8,40*max([x.get('dk',0) for x in l]))
    ap=z('ast_percent') if any(x['ast_percent'] is not None for x in l) else z('ast36');pas=61+13.5*ap+big*7+(3 if 78<=ht<=81 else 0)-2.2*max(0,z('tov_percent'))
    hn=66+6.5*ap+6*z('usg_percent')-3.5*z('tov_percent')-big*13+(3 if ht<=75 else 0)
    bp=z('obpm') if any(x['obpm'] is not None for x in l) else z('ws_48');db=z('dbpm') if any(x['dbpm'] is not None for x in l) else z('dws');ad=min(12,allD[pid])
    iq=57+5.6*max(-1,ap)*(1+.55*big)+5.2*bp+4.2*db-1.6*z('tov_percent')+min(6,yrs*.45)+ad*.55
    spd=88-(ht-72)*2.1-(wt-185)*.085+2.4*z('stl_percent')+min(7,60*max([x.get('dk',0) for x in l]))*(1-big*.6)+1.5*z('f_tr')
    phy=60+(ht-79)*2.6+(wt-218)*.27+3*z('trb36')+2*z('f_tr')
    per=61+6*z('stl_percent')+5*db-big*8+ad*1.6*(1-.45*big)
    hb=any(x['blk_percent'] is not None for x in l);prt=44+(9*z('blk_percent') if hb else (ht-80)*2.4+11*max(0,db)*(.4+.6*big))+(ht-78)*2.2+3*db+ad*1.5*(.3+.7*big)
    reb=58+13*(z('trb_percent') if any(x['trb_percent'] is not None for x in l) else z('trb36'))
    zs=[(x['z'],x['fga']) for x in l0 if x.get('z')]
    if zs:w=sum(b for _,b in zs);t=[sum(a[j]*b for a,b in zs)/w for j in(2,1,0)]
    else:q=min(.5,a3/max(1,sum(x['fga'] for x in p3))) if p3 else 0;t=[q,(1-q)*(.62-.26*big),(1-q)*(.38+.26*big)]
    s=sum(t) or 1
    O[pid]=[cl(v) for v in(s3,mid,rim,hn,pas,iq,spd,phy,per,prt,reb)]+[int(round(v/s*99)) for v in t];NM[pid]=i['player']
json.dump({k:''.join(f'{v:02d}' for v in l) for k,l in sorted(O.items())},open(OUT,'w'),separators=(',',':'))
if len(sys.argv)>3:
    print('    3P 中 下 HN PA IQ SP PH 外 リム RB | 比率')
    for k in sys.argv[3].split(','):print(NM[k][:18].ljust(18),O[k])
    for n,j in(('IQ',5),('パス',4),('3P',0),('外守',8),('リム',9),('フィジ',7),('速',6)):print(n,[(NM[k],O[k][j]) for k in sorted((k for k in O if sum(x['g'] for x in P[k])>300),key=lambda k:-O[k][j])[:16]])
