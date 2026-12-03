# -*- coding: utf-8 -*-
"""G2: список/убийство python-процессов прогонов. `--peek` только показать, иначе убить."""
import collections
import subprocess
import sys

out = subprocess.run(
    ['powershell', '-NoProfile', '-Command',
     'Get-CimInstance Win32_Process -Filter "Name=\'python.exe\'" | '
     'ForEach-Object { "{0}|{1}|{2}" -f $_.ProcessId, $_.ParentProcessId, $_.CommandLine }'],
    capture_output=True)
т = out.stdout.decode('mbcs', 'replace')
свои = []
кат = collections.Counter()
for л in т.splitlines():
    ч = л.split('|')
    if len(ч) < 3 or not ч[0].strip().isdigit():
        continue
    кл = л.lower()
    метка = ч[2][:90]
    кат[метка[:70]] += 1
    if ('paint_bands' in кл or 'spawn_main' in кл or 'g2_kontrol' in кл
            or 'g2_trace_run' in кл):
        свои.append(int(ч[0]))
for к, н in кат.most_common(25):
    print('%3d x %s' % (н, к))
print('мишени:', sorted(свои))
if '--peek' not in sys.argv:
    for p in sorted(свои):
        subprocess.run(['taskkill', '/PID', str(p), '/T', '/F'], capture_output=True)
