import importlib.util as u,datetime as d,sys,json
sys.path.insert(0,'/workspace/trader')
def L(n,p):
    sp=u.spec_from_file_location(n,p);m=u.module_from_spec(sp);sp.loader.exec_module(m);return m
w=L('whymod','/workspace/trader/why.py')
w.save_research_brief('bearish',0.55,'2026-12-10T08:58:00-05:00',headlines=json.load(open('/workspace/trader/research/hl.json')),context='auto')
s=L('sigmod','/workspace/trader/signals.py')
print(s.load_research(d.datetime.now(s.ET)))