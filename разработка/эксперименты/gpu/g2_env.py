# -*- coding: utf-8 -*-
"""G2: проверка чистоты стенда (CPU-конкуренты, 5090) — пишет в g2_env.txt/stdout."""
import subprocess
import sys


def main():
    out = []
    p = subprocess.run(['tasklist', '/FO', 'CSV'], capture_output=True)
    txt = p.stdout.decode('mbcs', 'replace')
    py = [l for l in txt.splitlines() if l.lower().startswith('"python')]
    out.append('python-процессов: %d' % len(py))
    for l in py[:40]:
        out.append('  ' + l)
    q = subprocess.run(
        ['nvidia-smi', '--query-gpu=index,name,utilization.gpu,memory.used',
         '--format=csv,noheader'], capture_output=True)
    out.append('GPU:')
    for l in q.stdout.decode('utf-8', 'replace').splitlines():
        out.append('  ' + l)
    r = subprocess.run(
        ['nvidia-smi', '--query-compute-apps=pid,gpu_uuid,used_memory',
         '--format=csv,noheader'], capture_output=True)
    out.append('compute-приложения (5090 = GPU-45167a35…):')
    for l in r.stdout.decode('utf-8', 'replace').splitlines():
        out.append('  ' + l)
    т = '\n'.join(out)
    with open('g2_env.txt', 'w', encoding='utf-8') as f:
        f.write(т + '\n')
    print(т)


if __name__ == '__main__':
    main()
