# SPDX-License-Identifier: GPL-3.0-only
import time,sys,os,dbus
from pathlib import Path
from PyQt6.QtCore import QObject,pyqtSlot as slot,pyqtSignal as Signal,QProcess,QTimer
import deckmodel as model
ROOT=Path(__file__).resolve().parent
class Deck(QObject):
    changed=Signal('QVariantMap')
    status=Signal(str)
    edited=Signal(int)
    pick=Signal(int,int)
    def __init__(self,s):
        super().__init__()
        self.s=s;self.role=0;self.serial=0;self.running=False;self.last=0;self.loaded=False
        self.data=model.defaults()
        self.editor=QProcess(self)
        self.editor.finished.connect(self.reloadEditor)
        self.editor.errorOccurred.connect(lambda *_:self.status.emit('快捷键编辑器启动失败'))
        if not model.PATH.exists():model.write(self.data)
        else:self.read()
    def read(self):
        try:self.data=model.read()
        except Exception:self.status.emit('配置无效，已保留原文件')
    def script(self,load):
        self.loaded=False
        key='y700-side-category'
        try:
            api=self.s.interface('org.kde.KWin','/Scripting','org.kde.kwin.Scripting')
            if api.isScriptLoaded(key,timeout=1):api.unloadScript(key,timeout=1)
            if load:
                sid=api.loadScript(str(ROOT/'category.js'),key,timeout=1)
                if sid>=0:self.s.interface('org.kde.KWin','/Scripting/Script'+str(sid),'org.kde.kwin.Script').run(timeout=1)
        except dbus.DBusException:self.role=0
    def category(self,role):
        if role in ('0','1','2','3','4'):
            self.loaded=True;self.serial+=1;self.role=int(role)
    def push(self):
        from copy import deepcopy
        catalog=deepcopy(self.data)
        for g in catalog['groups']:
            for r in g['items']:r['label']=model.caption(r['steps'])
        self.changed.emit(catalog)
    @slot(result=int)
    def current(self):
        self.push()
        return self.role if self.data['auto'] else 0
    @slot(str,result=str)
    def context(self,unused=''):
        try:return str(self.s.interface(self.s.KB,self.s.KP,self.s.EXT).ShortcutContext(timeout=.45))
        except dbus.DBusException:return '!'
    @slot()
    def touch(self):
        try:self.s.interface(self.s.KB,self.s.KP,self.s.EXT).ShortcutContext(reply_handler=lambda *_:None,error_handler=lambda *_:None)
        except dbus.DBusException:pass
    @slot(int,str)
    def edit(self,i,key):
        if self.editor.state()!=QProcess.ProcessState.NotRunning:
            self.status.emit('编辑器已经打开');return
        self.editor.start('/usr/bin/python3',[str(ROOT/'editor.py'),str(i),key or '-'])
    def reloadEditor(self,rc,*args):
        if rc:return
        old=self.data['pins']
        before=self.data['auto']
        self.read()
        if before!=self.data['auto']:self.script(True)
        self.push()
        try:
            g,pin=int(-1),int(-1)
            parts=bytes(self.editor.readAllStandardOutput()).decode().strip().split()
            if len(parts)==2:g,pin=map(int,parts)
            for i,p in enumerate(self.data['pins']):
                if old[i]!=p or pin==i or (pin==2 and p):self.pick.emit(i,6+i if p else i)
            if g>=0:self.edited.emit(min(g,len(self.data['groups'])-1))
        except ValueError:pass
    @slot(int,int,int)
    def move(self,i,j,n):
        if self.editor.state()!=QProcess.ProcessState.NotRunning:return
        if i not in range(len(self.data['groups'])):return
        rows=self.data['groups'][i]['items']
        if j in range(len(rows)) and n in range(len(rows)) and j!=n:
            rows.insert(n,rows.pop(j))
            try:model.write(self.data)
            except OSError:self.read();self.status.emit('排序未保存')
            self.push()
    @slot(str)
    def fire(self,key):
        if self.running or time.monotonic()-self.last<.20:return
        self.last=time.monotonic()
        r=model.item(self.data,key)
        if not r:self.status.emit("请先添加快捷键");return
        ctx=self.context('')
        if ctx in ('P','B'):
            self.status.emit('请先结束听写或选词，隐私框禁用');return
        seq=list(r['steps'])
        if seq[0].startswith('@'):
            try:
                action=seq[0][1:]
                accel=self.s.interface('org.kde.kglobalaccel','/component/kwin','org.kde.kglobalaccel.Component')
                if action not in model.SYSTEM or action not in accel.shortcutNames(timeout=.6):raise ValueError()
                accel.invokeShortcut(action,timeout=.8)
            except (dbus.DBusException,ValueError):self.status.emit('系统未提供此操作')
            return
        if ctx not in ('T','I'):
            self.status.emit('请先点选应用的输入区域');return
        if (ctx=='T' or self.role==3) and r['smart'] and seq in (['Ctrl+C'],['Ctrl+V']):seq=['Ctrl+Shift+'+seq[0][-1]]
        if len(seq)>1 and not self.loaded:
            self.status.emit('窗口检测尚未就绪，请稍后重试');return
        self.running=True
        self.step(seq,ctx,self.serial)
    def step(self,seq,ctx,serial):
        if serial!=self.serial or self.context('')!=ctx or (not self.loaded and len(seq)>1):
            self.running=False;self.status.emit('焦点变化，已停止');return
        try:
            sym,kc,mask=model.parse(seq[0],ctx=='T')
            name='org.fcitx.Fcitx5.VirtualKeyboardBackend'
            proxy=self.s.interface(name,'/virtualkeyboard',name+'1')
            t=dbus.UInt32(int(time.monotonic()*1000)&0xffffffff)
            for up in (False,True):
                proxy.ProcessKeyEvent(dbus.UInt32(sym),dbus.UInt32(kc),dbus.UInt32(mask),up,t,timeout=.45)
        except (dbus.DBusException,ValueError):
            self.running=False;self.status.emit('按键发送失败');return
        if len(seq)>1:QTimer.singleShot(145,lambda:self.step(seq[1:],ctx,serial))
        else:self.running=False
