import json, urllib.request, urllib.parse, urllib.error, time
B='http://127.0.0.1:8731'
STATS=[{'type':'weight','value':{'min':1},'filters':[]},{'type':'and','filters':[]},{'type':'not','filters':[]}]
def raw(lg, q):
    u=B+'/search?league='+urllib.parse.quote(lg)+'&query='+urllib.parse.quote(json.dumps(q, ensure_ascii=False), encoding='utf-8')
    t0=time.time()
    try:
        with urllib.request.urlopen(u, timeout=400) as r:
            j=json.loads(r.read().decode('utf-8'))
            return '200 total=%s n=%s  (%.0fs)' % (j.get('total'), len(j.get('result') or []), time.time()-t0)
    except urllib.error.HTTPError as e:
        b=''
        try: b=e.read().decode('utf-8','replace')[:120]
        except Exception: pass
        return 'HTTP %s %s' % (e.code, b)
    except Exception as e:
        return 'ERR ' + str(e)[:90]
for lg in ['永久','周年庆巅峰挑战','奥杜尔秘符']:
    q={'query':{'status':{'option':'online'},'stats':STATS}}
    print('%-16s -> %s' % (lg, raw(lg, q)), flush=True)