p='tools/hfr120_exp_suite.py'
s=open(p,encoding='utf-8').read().replace('\r\n','\n')
a='''        if action == "install":
            p.add_argument("--dry-run", action="store_true")'''
b='''        if action == "install":
            p.add_argument("--dry-run", action="store_true")
            p.add_argument("--force", action="store_true", help="透传引擎的 --force 安全门（真机写入必需）")'''
assert a in s, 'A miss'
s=s.replace(a,b,1)
a2='''    if action == "install" and args.dry_run:
        cmd.append("--dry-run")'''
b2='''    if action == "install" and args.dry_run:
        cmd.append("--dry-run")
    if action == "install" and getattr(args, "force", False):
        cmd.append("--force")'''
assert a2 in s, 'B miss'
s=s.replace(a2,b2,1)
open(p,'w',encoding='utf-8',newline='').write(s.replace('\n','\r\n'))
print('hfr120_exp_suite --force passthrough added')
