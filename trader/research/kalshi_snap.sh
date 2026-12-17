cd /tmp && curl -s "https://api.elections.kalshi.com/trade-api/v2/markets?series_ticker=KXINXU&status=open&limit=200" | /workspace/venv/bin/python -c "
import json,sys,datetime
d=json.load(sys.stdin);tag=datetime.date.today().strftime('%y%b%d').upper()
for m in d['markets']:
  b=float(m.get('yes_bid_dollars') or 0);a=float(m.get('yes_ask_dollars') or 0)
  if tag in m['ticker'] and 'H1600' in m['ticker'] and 0.03<b<0.97: print(m['ticker'],b,a)
"; for e in KXFEDDECISION-26DEC KXFEDDECISION-27JAN; do curl -s "https://api.elections.kalshi.com/trade-api/v2/markets?event_ticker=$e" | /workspace/venv/bin/python -c "
import json,sys
for m in json.load(sys.stdin)['markets']:
  b=float(m.get('yes_bid_dollars') or 0)
  if b>0.03: print(m['ticker'],b,m.get('yes_ask_dollars'))"; done; for s in QQQ CL=F ^GSPC TQQQ; do curl -s "https://query1.finance.yahoo.com/v8/finance/chart/$s?interval=5m&range=1d" -A Mozilla | /workspace/venv/bin/python -c "
import json,sys
r=json.load(sys.stdin)['chart']['result'][0];m=r['meta'];q=r['indicators']['quote'][0]
h=[x for x in q['high'] if x];l=[x for x in q['low'] if x]
print(m['symbol'],m['regularMarketPrice'],'prev',m.get('chartPreviousClose'),'hi',round(max(h),2),'lo',round(min(l),2))"; done