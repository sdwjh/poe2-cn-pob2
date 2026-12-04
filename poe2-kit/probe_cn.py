import sys
sys.path.insert(0, '.')
import market_probe as mp
for cat, rar in [('护甲', None), ('配饰', '唯一'), ('武器', None), ('护甲', '稀有')]:
    r = mp.search('周年庆巅峰挑战', cat, rar)
    print('%-6s %-6s -> %s total=%s n=%s %s' % (cat or '-', rar or '-',
          '200' if r.get('ok') else r.get('status'), r.get('total'),
          len(r.get('result') or []), (r.get('error') or '')[:60]), flush=True)