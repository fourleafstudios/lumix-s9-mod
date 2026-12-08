import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
lines = []
lines.append('echo MOOD-TEST-BEGIN')
lines.append('dq 11e5b4000')
lines.append('eq 11e5b4000 0011223344556677')
lines.append('dq 11e5b4000')
lines.append('echo MOOD-TEST-END')
open(r'D:\\DSH\\work\\lumix-s9-mod\\dist_sd_card\\T.TXT', 'w').write(chr(13).join(lines) + chr(13))
print('written')