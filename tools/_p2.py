
p='tools/audit_422.py'
s=open(p,encoding='utf-8',newline='').read().replace('\r\n','\n')
s=s.replace('''            if dw % 16 or dh % 16:
                fail("A4", "%s DESC 0x%09X 非 16 对齐: %dx%d" % (k, dva, dw, dh))''',
'''            # 1080 不是 16 的倍数（MB 对齐按 ceil 到 1088 处理），库存 H.264 FHD 记录本身就是 1080。
            if dw % 16 or (dh % 16 and dh != 1080):
                fail("A4", "%s DESC 0x%09X 非 16 对齐: %dx%d" % (k, dva, dw, dh))''',1)
s=s.replace('''        if w % 16 or h % 16:
            fail("A5", "%s 输出 %dx%d 非 16 对齐" % (k, w, h))''',
'''        if w % 16 or (h % 16 and h != 1080):
            fail("A5", "%s 输出 %dx%d 非 16 对齐" % (k, w, h))''',1)
open(p,'w',encoding='utf-8',newline='').write(s.replace('\n','\r\n'))
print('ok')
