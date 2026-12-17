
import json,urllib.request as U,datetime as D
def g(u):
  r=U.Request(u,headers={'User-Agent':'Mozilla/5.0'});return json.load(U.urlopen(r,timeout=20))
for s in ['QQQ','NQ=F','ES=F','^VIX','NVDA','^TNX','CL=F','TQQQ']:
  try:
    d=g(f'https://query2.finance.yahoo.com/v8/finance/chart/{s}?interval=5m&range=2d&includePrePost=true')['chart']['result'][0]
    m=d['meta'];pts=[(t,x) for t,x in zip(d['timestamp'],d['indicators']['quote'][0]['close']) if x]
    print(s,'last',round(pts[-1][1],2),'at',D.datetime.fromtimestamp(pts[-1][0],D.UTC).strftime('%H:%MZ'),'regClose',m.get('regularMarketPrice'))
  except Exception as e: print(s,'ERR',e)
B='https://api.elections.kalshi.com/trade-api/v2'
import sys
day=sys.argv[1] if len(sys.argv)>1 else D.datetime.now().strftime('%y%b%d').upper()
for ev in [f'KXINXU-{day}H1000',f'KXINXU-{day}H1600']:
  try: ms=g(f'{B}/markets?event_ticker={ev}&limit=500')['markets']
  except Exception as e: print(ev,'ERR',e);continue
  rows=sorted((m['floor_strike'],float(m['yes_bid_dollars']),float(m['yes_ask_dollars']),m.get('volume_fp')) for m in ms if float(m['yes_ask_dollars'])-float(m['yes_bid_dollars'])<=0.25)
  print('==',ev,'totvol',round(sum(float(m.get('volume_fp') or 0) for m in ms)))
  for r in rows:
    if 0.25<=(r[1]+r[2])/2<=0.7 and r[3] and float(r[3])>0: print('  ',r)
for ev in ['KXFEDDECISION-26DEC','KXFEDDECISION-27JAN']:
  for m in g(f'{B}/markets?event_ticker={ev}')['markets']: print(m['ticker'],m['yes_bid_dollars'],m['yes_ask_dollars'])
