import sys, io, time, subprocess
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
def fresh():
    import importlib
    import mlconsole
    importlib.reload(mlconsole)
    return mlconsole.Console('COM3', 115200, trace=False)
print('=== probe after eq-bad crashed shell ===')
try:
    c = fresh()
    c.write('version' + chr(13))
    print(repr(c.read(2.0, 0.3)))
    c.close()
except Exception as e:
    print('open failed:', e)