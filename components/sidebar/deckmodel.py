# SPDX-License-Identifier: GPL-3.0-only
"""User-defined buttons. Only explicit key chords or a known KWin action, never commands."""
import json,os,tempfile,uuid,re
from pathlib import Path
PATH=Path.home()/'.config/Y700/Shortcuts.json'
SYSTEM={'Overview':'窗口概览','Show Desktop':'显示桌面','Window Maximize':'最大化切换','Window Minimize':'最小化','Window Quick Tile Left':'左侧分屏','Window Quick Tile Right':'右侧分屏','Switch One Desktop to the Left':'左侧桌面','Switch One Desktop to the Right':'右侧桌面','ExposeAll':'所有窗口'}
MOD={'Ctrl':4,'Alt':8,'Shift':1,'Super':64}
KEYS={}
for row,base in [('1234567890-=',10),('QWERTYUIOP[]',24),("ASDFGHJKL;'",38),('ZXCVBNM,./',52),(chr(92),51),(chr(96),49)]:
    KEYS.update({v:(ord(v.lower()),base+i) for i,v in enumerate(row)})
KEYS.update({'Backspace':(0xff08,22),'Space':(32,65),'Enter':(0xff0d,36),'Tab':(0xff09,23),
 'Esc':(0xff1b,9),'Del':(0xffff,119),'Home':(0xff50,110),'End':(0xff57,115),'Ins':(0xff63,118),
 'Left':(0xff51,113),'Up':(0xff52,111),'Right':(0xff53,114),'Down':(0xff54,116),
 'PgUp':(0xff55,112),'PgDn':(0xff56,117)})
for i in range(12):KEYS['F'+str(i+1)]=(0xffbe+i,67+i if i<10 else 85+i)
SHIFT=dict(zip(chr(96)+"1234567890-=[]"+chr(92)+";',./",'~!@#$%^&*()_+{}|:"<>?'))
ROLES=['常用','浏览器','开发','终端','文件','系统']
def uid():return uuid.uuid4().hex[:12]
def parse(s,terminal=False):
    parts=s.split('+')
    mods=parts[:-1];k=parts[-1]
    if k not in KEYS or len(set(mods))!=len(mods) or any(m not in MOD for m in mods):raise ValueError('按键组合无效')
    mask=sum(MOD[m] for m in mods)
    if mask==4 and k=='Space':raise ValueError('Ctrl+空格会切换输入法，请换一个组合')
    sym,kc=KEYS[k]
    if mask&1 and len(k)==1:sym=ord(SHIFT.get(k,k))
    if terminal and mask==4 and len(k)==1 and k.isalpha():sym,kc=0x01000000|(ord(k)&31),0
    return sym,kc,mask
def caption(steps):
    return ' → '.join(SYSTEM.get(s[1:],s) if s.startswith('@') else s for s in steps)
def newitem(name,icon,steps,smart=False):
    return dict(id=uid(),name=name,icon=icon,steps=steps,smart=smart)
def defaults():
    groups=[]
    def group(name,buttons):
        rows=[]
        for row in buttons.split('|'):
            title,icon,seq=row.split(':')
            rows.append(newitem(title,icon,seq.split('>'),title in ('复制','粘贴')))
        groups.append(dict(id=uid(),name=name,items=rows))
    group('常用','复制:⧉:Ctrl+C|粘贴:▣:Ctrl+V|全选:▤:Ctrl+A|撤销:↶:Ctrl+Z|重做:↷:Ctrl+Shift+Z|保存:↓:Ctrl+S|返回:←:Alt+Left|前进:→:Alt+Right|查找:⌕:Ctrl+F')
    group('浏览器','返回:←:Alt+Left|前进:→:Alt+Right|刷新:↻:F5|新标签:＋:Ctrl+T|地址栏:◎:Ctrl+L|查找:⌕:Ctrl+F|恢复标签:↶:Ctrl+Shift+T|上一页签:‹:Ctrl+PgUp|下一页签:›:Ctrl+PgDn')
    group('开发','保存:↓:Ctrl+S|命令面板:⌘:Ctrl+Shift+P|查找文件:⌕:Ctrl+P|注释:/:Ctrl+/|格式化:{}:Shift+Alt+F|搜索:◎:Ctrl+Shift+F|快捷键表:⌨:Ctrl+K>Ctrl+S|撤销:↶:Ctrl+Z|重做:↷:Ctrl+Shift+Z')
    group('终端','复制:⧉:Ctrl+Shift+C|粘贴:▣:Ctrl+Shift+V|中断:■:Ctrl+C|清屏:◇:Ctrl+L|行首:⇤:Ctrl+A|行尾:⇥:Ctrl+E|新标签:＋:Ctrl+Shift+T|补全:⇥:Tab|退出:×:Esc')
    group('文件','复制:⧉:Ctrl+C|粘贴:▣:Ctrl+V|剪切:✂:Ctrl+X|重命名:✎:F2|上一级:↑:Alt+Up|新文件夹:＋:Ctrl+Shift+N')
    groups.append(dict(id=uid(),name='系统',items=[newitem(v,'◇',['@'+k]) for k,v in SYSTEM.items()]))
    return dict(version=1,groups=groups,pins=['',''],auto=True)
def validate(d):
    def check(ok):
        if not ok:raise ValueError('不支持的快捷键配置')
    def label(s,n):
        check(type(s)==str and 0<len(s.strip())<=n and s.isprintable())
    check(type(d)==dict and d.get('version')==1 and type(d.get('auto'))==bool)
    check(type(d['groups'])==list and 6<=len(d['groups'])<=20)
    seen=set();names=set();ids=set()
    def register(s):
        check(isinstance(s,str) and re.fullmatch('[a-f0-9]{12}',s) and s not in seen)
        seen.add(s)
    for i,g in enumerate(d['groups']):
        register(g['id']);label(g['name'],10)
        check(g['name'] not in names);names.add(g['name'])
        check(type(g['items'])==list and len(g['items'])<=36)
        for r in g['items']:
            register(r['id']);ids.add(r['id']);label(r['name'],12);label(r['icon'],3)
            check(type(r['smart'])==bool)
            seq=r['steps'];check(type(seq)==list and 1<=len(seq)<=6)
            for s in seq:
                label(s,42)
                if s.startswith('@'):check(s[1:] in SYSTEM and len(seq)==1)
                else:parse(s)
    check(type(d['pins'])==list and len(d['pins'])==2 and all(p in ids or p=='' for p in d['pins']))
    check(not d['pins'][0] or d['pins'][0]!=d['pins'][1])
    return d
def read(path=None):
    path=path or PATH
    if path.stat().st_size>262144:raise ValueError('文件过大')
    return validate(json.loads(path.read_text()))
def write(d,path=None):
    path=path or PATH
    validate(d)
    path.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False,encoding='utf8') as f:
        json.dump(d,f,ensure_ascii=False,indent=2)
    if os.path.getsize(f.name)>262144:
        os.unlink(f.name);raise ValueError("配置过大")
    os.replace(f.name,path)
def item(d,key):
    return next((r for g in d['groups'] for r in g['items'] if r['id']==key),None)
