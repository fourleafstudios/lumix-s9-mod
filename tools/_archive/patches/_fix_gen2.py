# -*- coding: utf-8 -*-
p='tools/gen_experiment_log.py'
s=open(p,encoding='utf-8').read()
start=s.index("    A('> 生成时间")
end=s.index("    A('')\n", start)
new = (
"    td = d.get('target_device', {}) or {}\n"
"    if isinstance(td, dict):\n"
"        td_txt = '%s %s' % (td.get('model',''), td.get('firmware_version','') and ('MC' if False else ''))\n"
"        td_txt = ('%s / Model %s / FW %s' % (td.get('model',''), td.get('model_code',''), td.get('firmware_version',''))).strip(' /')\n"
"    else:\n"
"        td_txt = str(td)\n"
"    fw = d.get('firmware_fingerprints', {}) or {}\n"
"    if isinstance(fw, dict):\n"
"        fw_txt = ', '.join('%s=%s' % (k, (v or {}).get('md5','')[:8]) for k, v in fw.items())\n"
"    else:\n"
"        fw_txt = str(fw)\n"
"    A('> 生成时间：%s ｜ 目标机：%s ｜ 固件指纹：%s' % (datetime.datetime.now().strftime('%Y-%m-%d %H:%M'), td_txt, fw_txt))\n"
)
s = s[:start] + new + s[end:]
open(p,'w',encoding='utf-8',newline=chr(10)).write(s)
print('header fixed')
