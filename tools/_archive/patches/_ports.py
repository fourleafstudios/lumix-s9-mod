import serial.tools.list_ports as lp
for p in lp.comports():
    print(p.device, hex(p.vid) if p.vid else None, p.pid, p.description, p.hwid)
