
import sys, os
sys.path.insert(0, r'D:/DSH/work/lumix-s9-mod/tools')
try:
    import serial.tools.list_ports as lp
    ports = [(p.device, p.description, p.vid, p.pid) for p in lp.comports()]
    print('serial ports:', len(ports))
    for p in ports: print('  ', p)
except Exception as e:
    print('list_ports failed:', e)
    try:
        from serial import Serial
        for n in range(1, 20):
            try:
                s = Serial('COM%d' % n, 115200, timeout=0.2); s.close()
                print('  COM%d openable' % n)
            except Exception:
                pass
    except Exception as e2:
        print('serial import failed:', e2)
