import re,base64,zlib,json,io
s=io.open('dist_web/payload.js',encoding='utf-8').read()
b=re.search(r'window.S9_PAYLOAD = "([A-Za-z0-9+/=]+)"',s).group(1)
d=json.loads(zlib.decompress(base64.b64decode(b),-15))
g2=d['g2']
k='x422_4k_og_50p'
print('g2 modes',len(g2),'has',k in g2)
print('ops',len(g2[k]['a']) if k in g2 else 0,'file',g2.get(k,{}).get('f'),'v2',g2.get(k,{}).get('v2'))
print('total g2 ops',sum(len(m['a']) for m in g2.values()))