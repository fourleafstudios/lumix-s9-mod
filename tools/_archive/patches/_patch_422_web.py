# -*- coding: utf-8 -*-
import io
def rw(p, fn):
    s=io.open(p,encoding='utf-8',newline='').read()
    crlf='\r\n' in s
    t=s.replace('\r\n','\n')
    t2=fn(t)
    if t2==t:
        print('NOCHANGE',p); return
    io.open(p,'w',encoding='utf-8',newline='').write(t2.replace('\n','\r\n') if crlf else t2)
    print('PATCHED',p)

def mls9(t):
    old='''    try:
        if EXP_TOOLS_DIR not in sys.path:
            sys.path.insert(0, EXP_TOOLS_DIR)
        import mlmode_s9_hfr_exp as _HX
        t.update({k: (_HX, v) for k, v in _HX.MODES.items()})
    except Exception:
        pass
    return t''',
    return t

# --- 1) mls9txt._mode_table add 422
def f1(t):
    anchor="""    except Exception:
        pass
    return t"""
    add="""    except Exception:
        pass
    try:
        import mlmode_s9_422_exp as _X4
        t.update({k: (_X4, v) for k, v in _X4.EXPERIMENTAL_MODES.items()})
    except Exception:
        pass
    return t"""
    assert t.count(anchor)==1, t.count(anchor)
    return t.replace(anchor,add,1)
rw('tools/mls9txt.py', f1)

# --- 2) _emit_payload: emit 422 verified subset
def f2(t):
    a="""def emit_modes(args):
    mods = {}
    for key in sorted(mlmode_s9.MODES):"""
    b="""EXTRA_422 = ('x422_4k_og_50p',)   # 唯一真机 PASS 的 4:2:2 档，其余仍在探索區


def emit_modes(args):
    mods = {}
    for key in sorted(mlmode_s9.MODES):"""
    assert t.count(a)==1, 'emit_modes anchor'
    t=t.replace(a,b,1)
    a2="""        m['t'] = key
        m['f'] = step.name + '.TXT'
        mods[key] = m
    return mods"""
    b2="""        m['t'] = key
        m['f'] = step.name + '.TXT'
        mods[key] = m
    try:
        import mlmode_s9_422_exp
        for key in EXTRA_422:
            assert key in mlmode_s9_422_exp.EXPERIMENTAL_MODES, key
            step = mls9txt.build_mode(key)
            ops = ops_from_text(step.lines)
            for va, _w, _k in ops:
                assert not (mls9txt.EEPROM_LO <= va <= mls9txt.EEPROM_HI), 'EEPROM write 0x%x' % va
                mls9txt.check_writable(va, 8)
            m = pack_ops(ops)
            m['t'] = key
            m['f'] = step.name + '.TXT'
            m['v2'] = 1
            mods[key] = m
    except ImportError:
        pass
    return mods"""
    t=t.replace(a2,b2,1)
    return t
rw('tools/webgen/_emit_payload.py', f2)

def f3(t):
    a="""    for key in sorted(mlmode_s9.MODES):
        checks += verify_single(mods, key, mls9txt.build_mode(key).lines)"""
    b="""    for key in sorted(mlmode_s9.MODES):
        checks += verify_single(mods, key, mls9txt.build_mode(key).lines)
    for key in EXTRA_422:
        if key in mods:
            checks += verify_single(mods, key, mls9txt.build_mode(key).lines)"""
    if t.count(a)!=1: raise SystemExit('verify anchor %d'%t.count(a))
    return t.replace(a,b,1)
rw('tools/webgen/_emit_payload.py', f3)