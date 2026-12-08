# -*- coding: utf-8 -*-
import io
p='tools/webgen/_emit_payload.py'
s=io.open(p,encoding='utf-8',newline='').read()
crlf='\r\n' in s
t=s.replace('\r\n','\n')
old='''        m["t"] = key
        m["f"] = step.name + ".TXT"
        mods[key] = m
    return mods'''
new='''        m["t"] = key
        m["f"] = step.name + ".TXT"
        mods[key] = m
    try:
        import mlmode_s9_422_exp
        for key in EXTRA_422:
            assert key in mlmode_s9_422_exp.EXPERIMENTAL_MODES, key
            step = mls9txt.build_mode(key)
            ops = ops_from_text(step.lines)
            for va, _w, _k in ops:
                assert not (mls9txt.EEPROM_LO <= va <= mls9txt.EEPROM_HI), "EEPROM write 0x%x" % va
                mls9txt.check_writable(va, 8)
            m = pack_ops(ops)
            m["t"] = key
            m["f"] = step.name + ".TXT"
            m["v2"] = 1
            mods[key] = m
    except ImportError:
        pass
    return mods'''
assert t.count(old)==1, t.count(old)
t=t.replace(old,new,1)
io.open(p,'w',encoding='utf-8',newline='').write(t.replace('\n','\r\n') if crlf else t)
print('patched emit_modes')