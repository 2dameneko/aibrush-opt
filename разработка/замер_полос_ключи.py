# замеры: полные ключи строки-мазка журнала
import glob, json, sys
sys.stdout.reconfigure(encoding='utf-8')
ф = sorted(glob.glob(r'out\_bands1400_n4\полоса_*.jsonl'))[1]
with open(ф, encoding='utf-8') as f:
    for l in f:
        d = json.loads(l)
        if 'seed' in d:
            print('ВСЕ КЛЮЧИ:', sorted(d.keys()))
            for k in ('path', 'points', 'core', 'end', 'start'):
                if k in d:
                    print(k, '=', str(d[k])[:200])
            break
