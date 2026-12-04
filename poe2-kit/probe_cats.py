import sys, os
sys.path.insert(0, '.')
import market_probe as mp
cases = [
    ('Body Armour', 'unique'), ('Body Armour', None),
    ('Ring', 'unique'), ('Charm', None),
    ('Flask: Life', None), ('One Hand Mace', 'unique'),
    ('armour', 'unique'),   # 对照：无效值
]
for cat, rar in cases:
    r = mp.search('周年庆巅峰挑战', cat, rar)
    print('%-14s %-8s -> %s total=%s n=%s %s' % (cat, rar or '-',
          '200' if r.get('ok') else r.get('status'), r.get('total'),
          len(r.get('result') or []), (r.get('error') or '')[:60]), flush=True)