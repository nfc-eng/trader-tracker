import importlib.util as u,datetime as d,sys;sys.path.insert(0,'/workspace/trader')
def L(n,p):
  sp=u.spec_from_file_location(n,p);m=u.module_from_spec(sp);sp.loader.exec_module(m);return m
s=L('sigmod','/workspace/trader/signals.py');r=s.load_research(d.datetime.now(s.ET));print({k:r[k] for k in ('bias','confidence','age_min')} if r else None)
w=L('whymod','/workspace/trader/why.py')
H=[
 dict(headline="Russian cargo ship Baltic Leader likely sank, struck by small attack craft and drones - Reuters",source="LiveSquawk (X)",url="https://x.com/LiveSquawk/status/2127482318981886460",time="2026-11-30T14:18:06-05:00"),
 dict(headline="White House AI czar Sacks: there's a gap between Amodei and his political operatives",source="FirstSquawk (X)",url="https://x.com/FirstSquawk/status/2127484908973314468",time="2026-11-30T14:28:23-05:00"),
 dict(headline="What's behind the surge in cybersecurity stocks. Plus, chip names extend their rebound",source="CNBC",url="https://www.cnbc.com/investingclub/2026/11/30/whats-behind-the-surge-in-cybersecurity-stocks-plus-chip-names-extend-their-rebound.html",time="2026-11-30T14:25:53-05:00"),
 dict(headline="Nvidia board not planning sweeping changes at this time - person familiar",source="DeItaone (X)",url="https://x.com/DeItaone/status/2127463386527216008",time="2026-11-30T13:02:52-05:00"),
 dict(headline="Anthropic set to announce it has broken encryption meant to guard against quantum computers",source="FirstSquawk (X)",url="https://x.com/FirstSquawk/status/2127473192327639374",time="2026-11-30T13:41:50-05:00"),
 dict(headline="SpaceX, other firms cut from Golden Dome space missile defense - BBG",source="LiveSquawk (X)",url="https://x.com/LiveSquawk/status/2127489225507344615",time="2026-11-30T14:45:32-05:00"),
]
o=w.save_research_brief('bullish',0.40,'2026-11-30T14:52:00-05:00',headlines=H,context='auto');print('saved',len(o.get('headlines',[])) if isinstance(o,dict) else o)
