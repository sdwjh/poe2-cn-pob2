import json, urllib.request, urllib.parse, urllib.error, time
B='http://127.0.0.1:8731'
STATS=[{'type':'weight','value':{'min':1},'filters':[]},{'type':'and','filters':[]},{'type':'not','filters':[]}]
def raw(lg, st):
    q={'query':{'status':{'option':st},'stats':STATS}}
    u=B+'/search?league='+urllib.parse.quote(lg)+'&query='+urllib.parse.quote(json.dumps(q, ensure_ascii=False), encoding='utf-8')
    try:
        with urllib.request.urlopen(u, timeout=400) as r:
            j=json.loads(r.read().decode('utf-8'))
            return '200 total=%s n=%s' % (j.get('total'), len(j.get('result') or []))
    except urllib.error.HTTPError as e:
        b=''
        try: b=e.read().decode('utf-8','replace')[:100]
        except Exception: pass
        return 'HTTP %s %s' % (e.code, b)
    except Exception as e:
        return 'ERR ' + str(e)[:80]
for lg in ['Standard','Hardcore']:
    for st in ['online','onlineleague']:
        print('%-10s %-14s -> %s' % (lg, st, raw(lg, st)), flush=True)