import json, urllib.request, urllib.parse, urllib.error
B='http://127.0.0.1:8731'
STATS=[{'type':'weight','value':{'min':1},'filters':[]},{'type':'and','filters':[]},{'type':'not','filters':[]}]
def raw(lg, st, tf=None):
    q={'query':{'status':{'option':st},'stats':STATS}}
    if tf is not None:
        q['query']['filters']={'type_filters':{'filters':tf}}
    u=B+'/search?league='+urllib.parse.quote(lg)+'&query='+urllib.parse.quote(json.dumps(q, ensure_ascii=False), encoding='utf-8')
    try:
        with urllib.request.urlopen(u, timeout=400) as r:
            j=json.loads(r.read().decode('utf-8'))
            return '200 total=%s n=%s' % (j.get('total'), len(j.get('result') or []))
    except urllib.error.HTTPError as e:
        b=''
        try: b=e.read().decode('utf-8','replace')[:110]
        except Exception: pass
        return 'HTTP %s %s' % (e.code, b)
    except Exception as e:
        return 'ERR ' + str(e)[:80]
tests = [
  ('永久','onlineleague',None),
  ('永久','online',{'rarity':{'option':'唯一'}}),
  ('奥杜尔秘符','online',None),
]
for lg, st, tf in tests:
    print('%-10s %-14s %-18s -> %s' % (lg, st, json.dumps(tf, ensure_ascii=False) if tf else '-', raw(lg, st, tf)), flush=True)