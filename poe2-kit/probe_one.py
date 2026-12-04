import sys
sys.path.insert(0, '.')
import market_probe as mp
for cat, rar in [('Body Armour','unique'), ('Ring', None)]:
    r = mp.search('周年庆巅峰挑战', cat, rar)
    print('%-12s %-8s -> %s total=%s n=%s %s' % (cat, rar or '-',
          '200' if r.get('ok') else r.get('status'), r.get('total'),
          len(r.get('result') or []), (r.get('error') or '')[:80]), flush=True)