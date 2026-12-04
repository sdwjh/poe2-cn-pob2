import json, urllib.request, urllib.parse, urllib.error
B='http://127.0.0.1:8731'
def raw(lg, q):
    u=B+'/search?league='+urllib.parse.quote(lg)+'&query='+urllib.parse.quote(json.dumps(q, ensure_ascii=False), encoding='utf-8')
    try:
        with urllib.request.urlopen(u, timeout=400) as r:
            j=json.loads(r.read().decode('utf-8'))
            return '200 total=%s n=%s' % (j.get('total'), len(j.get('result') or []))
    except urllib.error.HTTPError as e:
        b=''
        try: b=e.read().decode('utf-8','replace')[:150]
        except Exception: pass
        return 'HTTP %s %s' % (e.code, b)
    except Exception as e:
        return 'ERR ' + str(e)[:100]
STATS=[{'type':'weight','value':{'min':1},'filters':[]},{'type':'and','filters':[]},{'type':'not','filters':[]}]
variants = [
 ('1 无filters',      {'query':{'status':{'option':'online'},'stats':STATS}}),
 ('2 +misc_filters',  {'query':{'filters':{'misc_filters':{'disabled':False,'filters':{'mirrored':False}}},'status':{'option':'online'},'stats':STATS}}),
 ('3 +type_filters(护甲)', {'query':{'filters':{'type_filters':{'filters':{'category':{'option':'护甲'}}},'misc_filters':{'disabled':False,'filters':{'mirrored':False}}},'status':{'option':'online'},'stats':STATS}}),
 ('4 +type_filters(armour)', {'query':{'filters':{'type_filters':{'filters':{'category':{'option':'armour'}}},'misc_filters':{'disabled':False,'filters':{'mirrored':False}}},'status':{'option':'online'},'stats':STATS}}),
]
for name, q in variants:
    print('%-26s -> %s' % (name, raw('周年庆巅峰挑战', q)), flush=True)