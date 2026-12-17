cd /tmp && curl -s "https://api.elections.kalshi.com/trade-api/v2/markets?series_ticker=KXINXU&status=open&limit=200" > k_KXINXU.json; /workspace/venv/bin/python - <<'EOF'
import json
d=json.load(open('/tmp/k_KXINXU.json'))['markets']
d=[m for m in d if '26NOV30H1600' in m['event_ticker']]
d.sort(key=lambda m:m['ticker'])
for m in d:
  if 7290<=float(m['ticker'].split('-T')[-1])<=7400: print(m['ticker'],m.get('yes_bid_dollars'),m.get('yes_ask_dollars'))
EOF
for t in KXFEDDECISION-26DEC-H25 KXFEDDECISION-27JAN-H25 KXFEDDECISION-27JAN-H0; do curl -s https://api.elections.kalshi.com/trade-api/v2/markets/$t | /workspace/venv/bin/python -c "import json,sys;m=json.load(sys.stdin)['market'];print(m['ticker'],m.get('yes_bid_dollars'),m.get('yes_ask_dollars'))"; done
curl -s "https://query1.finance.yahoo.com/v8/finance/chart/QQQ?interval=1m&range=1d" -A Mozilla | /workspace/venv/bin/python -c "import json,sys;r=json.load(sys.stdin)['chart']['result'][0];m=r['meta'];q=r['indicators']['quote'][0];print('QQQ',m['regularMarketPrice'],m.get('chartPreviousClose'),'hi',max(x for x in q['high'] if x),'lo',min(x for x in q['low'] if x))"
