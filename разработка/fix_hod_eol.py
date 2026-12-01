# CRLF-гигиена Stroke_tail_ХОД.md: правки edit-инструмента заносят LF; приводим всё к CRLF.
import io, sys
п = r'E:\Neural\aibrush-opt\разработка\Stroke_tail_ХОД.md'
s = open(п, encoding='utf-8', newline='').read()
lf = sum(1 for l in s.split('\n') if '\r' not in l and l != '')
if lf:
    s = s.replace('\r\n', '\n').replace('\n', '\r\n')
    open(п, 'w', encoding='utf-8', newline='').write(s)
print('LF-строк было:', lf, '→ стало CRLF')
