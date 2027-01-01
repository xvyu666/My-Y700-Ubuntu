#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-only
"""Y700 Plasma Keyboard. One Fcitx5 session, optional filtered contact helper, no keystroke log."""
import sys, os, re, time, json, signal, subprocess
os.environ.update(QT_QPA_PLATFORM="wayland", QT_WAYLAND_SHELL_INTEGRATION="layer-shell",
                  QT_IM_MODULE="compose", QT_QUICK_CONTROLS_STYLE="Basic")
from PyQt6.QtCore import QObject, pyqtSlot as slot, pyqtSignal as Signal, QTimer, QUrl, QMargins, QSettings, Qt
from PyQt6.QtGui import QGuiApplication,QRegion
from PyQt6.QtQuick import QQuickWindow,QQuickItem
from PyQt6.QtQml import QQmlApplicationEngine
import dbus, dbus.service, dbus.mainloop.glib

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import socket
from PyQt6.QtCore import QSocketNotifier,QProcess
ROOT=Path(__file__).resolve().parent
CHINESE='wetypex' if Path('/usr/share/fcitx5/inputmethod/wetypex.conf').is_file() else 'pinyin'
FRONT='org.fcitx.Fcitx5.VirtualKeyboard'
FP='/org/fcitx/virtualkeyboard/impanel'
FI=FRONT+'1'
BACK=FRONT+'Backend'
BI=BACK+'1'
CTRL='org.fcitx.Fcitx5'
CI='org.fcitx.Fcitx.Controller1'
OSK='fyi.fortime.Fcitx5Osk'
OP='/fyi/fortime/Fcitx5Osk/Controller'
OI=OSK+'.Controller1'
KV='org.kde.kwin.VirtualKeyboard'
PROP='org.freedesktop.DBus.Properties'
# Keysym and XKB code, in the same order as Plasma Keyboard's Latin/Chinese layout.
keys={}
for row,base in [('1234567890-=',10),('qwertyuiop[]',24),("asdfghjkl;'",38),('zxcvbnm,./',52),('\\',51),(chr(96),49)]:
    keys.update({v:(ord(v),base+i) for i,v in enumerate(row)})
shifted=dict(zip('~!@#$%^&*()_+{}|:"<>?',chr(96)+"1234567890-=[]\\;',./"))
keys.update({'back':(0xff08,22),'space':(32,65),'enter':(0xff0d,36),'tab':(0xff09,23),
 'esc':(0xff1b,9),'ins':(0xff63,118),'del':(0xffff,119),'home':(0xff50,110),'end':(0xff57,115),
 'left':(0xff51,113),'up':(0xff52,111),'right':(0xff53,114),'down':(0xff54,116),
 'pgup':(0xff55,112),'pgdn':(0xff56,117),'shift':(0xffe1,50)})
for i in range(12): keys['F'+str(i+1)]=(0xffbe+i,67+i if i<10 else 85+i)
def emit_call(name,path,interface,method,sig='',*args):
    msg=dbus.lowlevel.MethodCallMessage(name,path,interface,method)
    msg.set_no_reply(True)
    if sig:msg.append(*args, signature=sig)
    bus.send_message(msg)
def current():
    return str(controller.CurrentInputMethod(timeout=1))
def status():
    try:
        d=json.loads(subprocess.check_output(['fcitx5-wetypex-voice','status'],timeout=2,stderr=subprocess.DEVNULL))
        return d.get('state','unavailable') if d.get('ok',True) else 'unavailable'
    except Exception:return 'unavailable'
class Bridge(QObject):
    opened=Signal(bool)
    changed=Signal(str)
    options=Signal('QStringList',bool,bool)
    composing=Signal(str)
    warning=Signal(str)
    sensitive=Signal(bool)
    voice=Signal(str)
    checked=Signal(str,int)
    def __init__(self):
        super().__init__()
        self.shown=False;self.im='';self.lst=[];self.vstage='';self.gen=0
        self.manual=False;self.block=False;self.lastTap=0;self.lastHide=0
        self.auto=QSettings('Y700','PlasmaTyping')
        self.pool=ThreadPoolExecutor(max_workers=1)
        self.checked.connect(self.gotStatus)
        self.hideSoon=QTimer(self);self.hideSoon.setSingleShot(True)
        self.hideSoon.timeout.connect(lambda:self.display(False))
        self.probe=QTimer(self);self.probe.timeout.connect(self.query)
        self.probe.setInterval(520);self.busy=False
        self.focusTime=0;self.kind="O";self.kactive=False;self.secure=False;self.hasBridge=False
        self.fromSide=False
        self.releaseVoice=False
        self.mode=0
        self.firstNormal=True
        self.deckUntil=0;self.tapQuery=None
        self.voiceKey=False
        self.locked=False;self.fingerDown=self.fingerUp=self.fieldHint=0.
    def bindFocus(self):
        self.path=os.path.join(os.environ['XDG_RUNTIME_DIR'],'y700-focus.sock')
        self.sock=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM)
        self.sock.setblocking(False)
        Path(self.path).unlink(missing_ok=True)
        self.sock.bind(self.path)
        os.chmod(self.path,0o600)
        self.watcher=QSocketNotifier(self.sock.fileno(),QSocketNotifier.Type.Read,self)
        self.watcher.activated.connect(self.focusEvent)
        self.hasBridge=False
        self.raiseSoon=QTimer(self);self.raiseSoon.setSingleShot(True)
        self.raiseSoon.timeout.connect(self.maybeOpen)
    def resetTap(self):
        self.tapQuery=None
        self.fingerDown=0.
        self.fingerUp=0.
        self.fieldHint=0.
        self.raiseSoon.stop()
    def hint(self):
        # Focus/caret or an explicit application request alone never opens the panel.
        self.fieldHint=time.monotonic()
        if self.fingerUp and self.fieldHint-self.fingerUp<=.16:
            self.raiseSoon.start(42)
    def contact(self,edge):
        now=time.monotonic()
        if now<self.deckUntil or edge=='X' or self.shown or self.vstage or not self.autoEnabled() or self.locked:
            self.resetTap()
        elif edge=='D':
            last=self.fieldHint
            self.resetTap()
            if now-self.lastHide<.09:return
            self.fingerDown=now
            # The compositor and the contact pipe may arrive in either order.
            if now-last<.045:self.fieldHint=last
        elif edge=='U':
            if not self.fingerDown or now-self.fingerDown>.43:
                self.resetTap();return
            self.fingerUp=now
            self.raiseSoon.start(82)
    def eligible(self):
        now=time.monotonic()
        if self.shown or self.locked or not self.autoEnabled() or self.vstage:return
        if not self.fingerUp or now-self.fingerUp>.24:return
        valid=self.kind in ('I','P','T') if self.hasBridge else self.kactive
        if not valid:return
        if self.kind!='T' and not (self.fingerDown-.045<=self.fieldHint<=self.fingerUp+.16):return
        return True
    def maybeOpen(self):
        if self.tapQuery or not self.eligible():return
        # Verify the specific gesture at the layer-shell window. A terminal may
        # keep focus while any overlay is touched, so focus alone is insufficient.
        token=self.tapQuery=object()
        def finish(panel):
            if self.tapQuery is not token:return
            self.tapQuery=None
            if panel:self.resetTap()
            elif self.eligible():self.request(True,False)
        def failed(exc):
            missing=exc.get_dbus_name() in ('org.freedesktop.DBus.Error.ServiceUnknown',
                'org.freedesktop.DBus.Error.NameHasNoOwner','org.freedesktop.DBus.Error.UnknownMethod')
            # The keyboard also works by itself. Ignore a timed-out gesture.
            finish(not missing)
        try:
            bus.call_async('org.y700.Side','/Side','org.y700.Side','IsPanelTap','d',
                (self.fingerDown,),finish,failed,timeout=.16,require_main_loop=True)
        except dbus.DBusException as exc:failed(exc)
    def contactData(self):
        for edge in bytes(self.source.readAllStandardOutput()).decode('ascii','ignore'):
            if edge in ('D','U','X'):self.contact(edge)
    def contactStart(self):
        if self.locked or not self.autoEnabled() or self.source.state()!=QProcess.ProcessState.NotRunning:return
        helper='/usr/local/libexec/my-y700-contact'
        if Path(helper).is_file():self.source.start('/usr/bin/sudo',['-n',helper])
    def lockChanged(self,locked):
        self.locked=bool(locked)
        self.resetTap()
        if self.locked:
            self.source.terminate()
            # The session is locking. Never send an Escape to a new target.
            if self.vstage:
                if self.vstage!='准备中':
                    self.pool.submit(subprocess.run,['fcitx5-wetypex-voice','cancel'],
                                     stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=3)
                self.gen+=1
                self.stage('')
            if self.shown:self.request(False)
        else:self.contactStart()
    def bindContact(self):
        self.source=QProcess(self)
        self.source.readyReadStandardOutput.connect(self.contactData)
        self.source.setStandardErrorFile(QProcess.nullDevice())
        self.source.finished.connect(lambda *_:QTimer.singleShot(8000,self.contactStart))
        bus.add_signal_receiver(self.lockChanged,'ActiveChanged','org.freedesktop.ScreenSaver',
                                bus_name='org.freedesktop.ScreenSaver',path='/ScreenSaver')
        try:
            saver=bus.get_object('org.freedesktop.ScreenSaver','/ScreenSaver',introspect=False)
            self.locked=bool(dbus.Interface(saver,'org.freedesktop.ScreenSaver').GetActive(timeout=.5))
        except dbus.DBusException:pass
        self.contactStart()
    def stopContact(self):
        self.locked=True
        self.source.terminate()
        self.source.waitForFinished(700)
    def focusEvent(self):
        while True:
            try:ev=self.sock.recv(1).decode('ascii','ignore')
            except BlockingIOError:break
            if ev=='C':
                if self.kind in ('I','P','T'):self.hint()
                continue
            if ev not in ('P','I','T','X','p','i','t','x','H','O'):continue
            self.hasBridge=True
            if ev=='H':
                self.resetTap()
                if self.shown and not self.manual:self.hideSoon.start(90)
                self.raiseSoon.stop()
                continue
            if self.vstage and (ev in ('O','X','P','p','x') or ev in ('I','T') and self.kind in ('I','T')):
                # The old target has gone. Never send Escape or a space to the next application.
                if self.vstage!='准备中':
                    self.pool.submit(subprocess.run,['fcitx5-wetypex-voice','cancel'],
                                     stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=3)
                self.gen+=1
                self.stage('')
                self.warning.emit('输入位置已变化，听写已取消')
            old=self.kind
            self.kind=ev.upper()
            if self.kind in ('O','X'):
                self.raiseSoon.stop()
                # A manual open from the desktop may receive duplicate no-focus reports.
                if self.shown and (not self.manual or old in ('I','T','P')):
                    self.hideSoon.start(205)
                self.block=False
                continue
            self.secure=self.kind=='P'
            self.sensitive.emit(self.secure)
            if self.secure:
                self.clear()
                if self.vstage:self.stopVoice(True)
            if ev.islower() and old==self.kind:continue
            self.hideSoon.stop()
            self.focusTime=time.monotonic()
            self.hint()
            if self.shown:QTimer.singleShot(80,self.sync)

    @slot(int)
    def changeMode(self,mode):
        if mode not in (0,1,2) or self.vstage:return
        self.mode=mode
        self.firstNormal=self.secure
        self.auto.setValue('mode',mode)
        self.clear()
        if not self.secure:
            self.ensureIM('keyboard-us' if mode==2 else CHINESE)
        self.changed.emit(self.im)
    def ensureIM(self,target):
        # Check the actual focused context, not a possibly delayed activation signal.
        try:
            actual=current()
            if actual!=target:
                controller.SetCurrentIM(target,timeout=.45)
                actual=current()
            self.setim(actual)
            if actual==target:return True
        except dbus.DBusException:pass
        self.warning.emit('输入法尚未就绪，请重试')
        return False
    def enforce(self):
        if self.mode==2 and not self.vstage and self.shown and not self.secure:
            self.ensureIM('keyboard-us')
    def sync(self):
        try:self.setim(current())
        except dbus.DBusException:self.warning.emit('正在连接输入法')
        if self.im!='keyboard-us' and self.mode==2:self.enforce()
        if self.firstNormal and self.shown and self.mode!=2 and not self.secure and self.kind in ('I','T') and not self.vstage:
            self.firstNormal=not self.ensureIM(CHINESE)
    def setim(self,s):
        if s!=self.im:
            self.im=s;self.clear()
            self.changed.emit(s)
            if self.mode==2 and s!='keyboard-us' and not self.vstage:
                QTimer.singleShot(0,self.enforce)
    def clear(self):
        self.lst=[];self.options.emit([],False,False);self.composing.emit('')
    def display(self,v):
        self.hideSoon.stop()
        if not v:self.manual=False
        if self.shown==v:return
        if not v and self.vstage:self.stopVoice(True)
        self.shown=v
        if v:
            self.sync()
            self.changed.emit(self.im)
        else:
            self.clear()
        self.opened.emit(v)
        assist.PropertiesChanged(OI,{'Visible':dbus.Boolean(v)},[])
        emit_call(BACK,'/virtualkeyboard',BI,'ProcessVisibilityEvent','b',v)
    def request(self,v,manual=True):
        if v and self.locked:return
        self.resetTap()
        self.manual=manual and v
        self.block=not v and manual
        if not v:self.lastHide=time.monotonic()
        self.display(v)
        emit_call(CTRL,'/virtualkeyboard','org.fcitx.Fcitx.VirtualKeyboard1',
                  'ShowVirtualKeyboard' if v else 'HideVirtualKeyboard')
    def onShow(self):
        if self.shown:
            if self.kind not in ('O','X'):self.hideSoon.stop()
            return
        self.hint()
    def onHide(self):
        # A physical key can cause both PhysicalKeyboard and a panel Hide callback.
        # Manual visibility survives both; real focus loss has its own timer.
        if self.manual:return
        if self.kind in ('I','P','T') and time.monotonic()-self.focusTime<.22:return
        if self.shown:self.hideSoon.start(190)
    def active(self,*args):
        try:v=bool(kprops.Get(KV,'active',timeout=.5))
        except dbus.DBusException:return
        wasActive=self.kactive
        self.kactive=v
        if self.hasBridge:return
        if not v:
            self.block=False
            if self.shown and (not self.manual or wasActive):self.hideSoon.start(230)
        elif self.autoEnabled():
            self.hideSoon.stop()
            self.hint()
    @slot(result=bool)
    def autoEnabled(self):return self.auto.value('auto',True,type=bool)
    @slot(bool)
    def automatic(self,v):
        self.auto.setValue('auto',v)
        self.resetTap()
        if hasattr(self,'source'):
            if v:self.contactStart()
            else:self.source.terminate()
    @slot(str,int,result=int)
    def read(self,k,default):return self.auto.value(k,default,type=int)
    @slot(str,int)
    def save(self,k,v):self.auto.setValue(k,v)
    @slot(int,int,result=QMargins)
    def margins(self,x,y):return QMargins(x,0,0,y)
    @slot()
    def closePanel(self):self.request(False)
    @slot()
    def toggle(self):
        if self.secure or self.mode==2:return
        self.firstNormal=False
        self.clear()
        self.choose('keyboard-us' if self.im in ('wetypex','pinyin') else CHINESE)
    def choose(self,im):
        emit_call(CTRL,'/controller',CI,'SetCurrentIM','s',im)
        QTimer.singleShot(75,self.sync)
    @slot(str,int)
    def tap(self,k,mod=0):
        if self.vstage and not self.voiceKey:return
        if not self.shown and not (self.fromSide and self.vstage and k in ('shift','space','esc')):return
        if self.mode==2 and not self.voiceKey:
            if self.vstage or not self.ensureIM('keyboard-us'):return
            # Avoid invoking the Fcitx Control+Space language hotkey.
            if k=='space' and mod==4:
                self.warning.emit('Ctrl + 空格是系统输入法切换键，开发模式已屏蔽')
                return
        if k in shifted:
            sym=ord(k);kc=keys[shifted[k]][1];mod|=1
        elif len(k)==1 and k.isupper():
            sym=ord(k);kc=keys[k.lower()][1];mod|=1
        elif k in keys:sym,kc=keys[k]
        else:return
        if self.kind=='T' and mod==4 and len(k)==1 and k.isalpha():
            sym,kc=0x01000000|(ord(k)&31),0
        self.lastTap=time.monotonic()
        now=int(self.lastTap*1000)&0xffffffff
        for up in [False,True]:
            emit_call(BACK,'/virtualkeyboard',BI,'ProcessKeyEvent','uuubu',sym,kc,mod,up,now)
    @slot(str)
    def clipboardKey(self,k):
        self.tap(k,5 if self.kind=='T' else 4)
    @slot(int)
    def select(self,i):
        if self.shown and 0<=i<len(self.lst) and self.lst[i]:
            self.clear()
            emit_call(BACK,'/virtualkeyboard',BI,'SelectCandidate','i',i)
    @slot(bool)
    def page(self,n):
        emit_call(BACK,'/virtualkeyboard',BI,'NextPage' if n else 'PrevPage')
    def candidates(self,items,prev,nxt):
        if not self.shown or self.secure or self.mode==2:return
        a=[str(t) for t in items]
        if self.im=='wetypex' and len(a)>1 and re.match(r'^1(?!\d)',a[0]) and re.match(r'^2(?!\d)',a[1]):
            a=[re.sub(r'^[1-9]\s*(?=[^\d])','',s) for s in a]
        self.lst=a;self.options.emit(a,prev,nxt)
    def voiceTap(self,k,mod=0):
        self.voiceKey=True
        try:self.tap(k,mod)
        finally:self.voiceKey=False
    def stage(self,s):
        self.vstage=s;self.voice.emit(s)
        if not s:
            self.probe.stop()
            if self.mode==2 and not self.secure and self.im in ('wetypex','pinyin'):
                self.ensureIM('keyboard-us')
            self.fromSide=False
            self.releaseVoice=False
        elif s=='正在听' and self.releaseVoice:
            self.releaseVoice=False
            self.stopVoice(False)
    def query(self):
        if self.busy:return
        self.busy=True;g=self.gen
        self.pool.submit(status).add_done_callback(lambda f:self.checked.emit(f.result(),g))
    @slot(str,int)
    def gotStatus(self,s,g):
        self.busy=False
        if g!=self.gen:
            if self.vstage=='准备中':self.query()
            return
        if not self.vstage:return
        active=s in ('recording','starting','running','listening','recognizing','polishing')
        if self.vstage=='准备中':
            if active or s=='unavailable' or not (self.shown or self.fromSide) or self.secure:
                self.stage('');self.warning.emit('语音已占用或服务不可用');return
            if self.im!='wetypex':
                if not self.ensureIM('wetypex'):
                    self.stage('');return
            QTimer.singleShot(140,lambda:self.beginVoice(g))
        elif time.monotonic()-self.voiceStart>125:
            self.stopVoice(True)
        elif active:
            if s in ('recognizing','polishing'):self.stage('识别中')
            elif self.vstage!='识别中':self.stage('正在听')
        elif s=='unavailable' and time.monotonic()-self.voiceStart>4:
            self.stopVoice(True);self.warning.emit('微信语音连接中断')
        elif s in ('cancelled','error','final','idle') and time.monotonic()-self.voiceStart>1.0:
            if s=='error':self.warning.emit('未能识别，请重试')
            elif self.vstage=='启动中':self.warning.emit('请检查麦克风与微信输入法')
            self.stage('')

    def beginVoice(self,g):
        if g!=self.gen:return
        if not (self.shown or self.fromSide) or self.secure:
            self.stage('');return
        self.sync()
        if self.im!='wetypex':
            self.stage('');self.warning.emit('此输入框无法使用微信语音');return
        self.voiceStart=time.monotonic();self.stage('启动中')
        self.voiceTap('shift',68);self.probe.start()
    @slot()
    def mic(self):
        if CHINESE!='wetypex':self.warning.emit('语音需要单独安装微信输入法适配层');return
        if self.secure:self.warning.emit('此输入框不支持语音');return
        if self.vstage:self.stopVoice(False);return
        if self.lst:
            self.fromSide=False
            self.warning.emit('请先完成选词');return
        self.gen+=1;self.stage('准备中');self.query()
    @slot(bool)
    def stopVoice(self,cancel):
        if not self.vstage:return
        if self.vstage in ('准备中','启动中') and not cancel:
            self.releaseVoice=True
            return
        if self.vstage=='准备中':
            self.gen+=1;self.stage('');return
        if self.vstage!='识别中' or cancel:
            self.voiceTap('esc' if cancel else 'space',0)
        if cancel:self.gen+=1;self.stage('')
        else:self.stage('识别中')
class Impanel(dbus.service.Object):
    @dbus.service.method(FI)
    def ShowVirtualKeyboard(self):appui.onShow()
    @dbus.service.method(FI)
    def HideVirtualKeyboard(self):appui.onHide()
    @dbus.service.method(FI,in_signature='asbbii')
    def UpdateCandidateArea(self,items,prev,nxt,page,cursor):
        appui.candidates(items,bool(prev),bool(nxt))
    @dbus.service.method(FI,in_signature='s')
    def UpdatePreeditArea(self,s):
        if appui.shown and not appui.secure and appui.mode!=2:appui.composing.emit(str(s))
    @dbus.service.method(FI,in_signature='i')
    def UpdatePreeditCaret(self,i):pass
    @dbus.service.method(FI,in_signature='s')
    def NotifyIMActivated(self,s):appui.setim(str(s))
    @dbus.service.method(FI,in_signature='s')
    def NotifyIMDeactivated(self,s):appui.clear()
    @dbus.service.method(FI)
    def NotifyIMListChanged(self):QTimer.singleShot(50,appui.sync)
SIDE='org.y700.Typing1'
class Assist(dbus.service.Object):
    @dbus.service.method(SIDE,out_signature='s')
    def ShortcutContext(self):
        # The shortcut palette is an input surface. Don't count its taps as field taps.
        appui.resetTap()
        appui.deckUntil=time.monotonic()+.055
        if appui.locked or appui.secure:return 'P'
        if appui.vstage or appui.lst:return 'B'
        return appui.kind
    @dbus.service.signal(SIDE,signature='s')
    def VoiceChanged(self,s):pass
    @dbus.service.signal(SIDE,signature='s')
    def Alert(self,s):pass
    @dbus.service.signal(SIDE,signature='biiii')
    def Geometry(self,shown,x,y,w,h):pass
    @dbus.service.method(SIDE,out_signature='biiiis')
    def State(self):
        shown=win.isVisible()
        x=int(win.property('safeX')) if win.property('floating') else 0
        y=int(win.property('safeY')) if win.property('floating') else 0
        return shown,x,y,int(win.property('boardW')),int(win.property('boardH')),appui.vstage
    def scheduleRect(self,*args):
        if not self.rectTick.isActive():self.rectTick.start(0)
    def resized(self,*args):
        if win.property('boardW') is None or win.property('boardH') is None:return
        floating=win.property('floating')
        vals=self.State()[:5]
        x,y,width,height=vals[1:]
        # Surface coordinates stay fixed. Only the board accepts pointer/touch input.
        region=QRegion(x,win.height()-y-height,width,height) if floating else QRegion()
        if win.mask()!=region:win.setMask(region)
        if vals!=getattr(self,'_lastRect',None):
            self._lastRect=vals
            self.Geometry(*vals)
    @dbus.service.method(SIDE,in_signature='s',out_signature='s')
    def Voice(self,op):
        if op=='status':return appui.vstage
        if appui.locked:return '屏幕已锁定'
        if op=='start':
            if CHINESE!='wetypex':return '语音需要单独安装微信输入法适配层'
            if appui.vstage:return '听写正在进行'
            if appui.secure or appui.kind=='P':return '隐私输入框禁用听写'
            if not appui.hasBridge or appui.kind not in ('I','T'):return '请先点选输入框'
            if appui.lst:return '请先完成选词'
            appui.fromSide=True
            appui.mic()
        elif op in ('finish','cancel') and appui.vstage:
            appui.stopVoice(op=='cancel')
        return ''

    @dbus.service.method(OI,in_signature='b')
    def ChangeVisible(self,v):appui.request(bool(v))
    @dbus.service.method(OI)
    def ForceShow(self):appui.request(True)
    @dbus.service.method(OI)
    def ForceHide(self):appui.request(False)
    @dbus.service.method(PROP,in_signature='ss',out_signature='v')
    def Get(self,iface,k):
        if iface==OI and k=='Visible':return dbus.Boolean(appui.shown)
        raise dbus.exceptions.DBusException('Unknown property')
    @dbus.service.method(PROP,in_signature='s',out_signature='a{sv}')
    def GetAll(self,iface):return {'Visible':dbus.Boolean(appui.shown)}
    @dbus.service.signal(PROP,signature='sa{sv}as')
    def PropertiesChanged(self,i,p,v):pass

def initialize():
    global app,bus,appui,controller,assist,panel,kprops,engine,win,timer
    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    app=QGuiApplication(sys.argv);app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("Y700 Plasma Keyboard")
    bus=dbus.SessionBus()
    controller=dbus.Interface(bus.get_object(CTRL,'/controller',introspect=False),CI)
    kprops=dbus.Interface(bus.get_object('org.kde.KWin','/VirtualKeyboard',introspect=False),PROP)
    appui=Bridge()
    engine=QQmlApplicationEngine()
    engine.rootContext().setContextProperty('bridge',appui)
    layout=Path('/usr/share/plasma/keyboard/layouts/zh_CN/main.qml').read_text()
    letters=''.join(re.findall(r'key:\s+Qt.Key_([A-Z])\b',layout)).lower()
    if len(set(letters))!=26 or len(letters)!=26:letters='qwertyuiopasdfghjklzxcvbnm'
    engine.rootContext().setContextProperty("plasmaLetters",letters)
    engine.load(QUrl.fromLocalFile(str(ROOT/'Keyboard.qml')))
    if not engine.rootObjects():raise SystemExit(2)
    win=engine.rootObjects()[0]
    appui.mode=win.property('mode')
    panel=Impanel(bus,FP);assist=Assist(bus,OP)
    for name in (FRONT,OSK):
        if bus.request_name(name,dbus.bus.NAME_FLAG_DO_NOT_QUEUE)!=1:raise SystemExit('Keyboard already running')
    bus.add_signal_receiver(appui.active,'activeChanged',KV,bus_name='org.kde.KWin',path='/VirtualKeyboard')
    appui.voice.connect(assist.VoiceChanged)
    appui.warning.connect(assist.Alert)
    assist.rectTick=QTimer(appui);assist.rectTick.setSingleShot(True)
    assist.rectTick.timeout.connect(assist.resized)
    for event in (win.visibleChanged,win.widthChanged,win.heightChanged,win.boardWChanged,win.boardHChanged,win.floatingChanged):
        event.connect(assist.resized)
    for event in (win.safeXChanged,win.safeYChanged):
        event.connect(assist.scheduleRect)
    assist.resized()
    appui.bindFocus()
    if __name__=='__main__':
        appui.bindContact()
        app.aboutToQuit.connect(appui.stopContact)
    appui.sync()
    signal.signal(signal.SIGTERM,lambda *_:app.quit())
    # Use a wakeup fd for SIGTERM instead of waking 2.5 times/sec while idle.
    global wake
    wake=os.pipe2(os.O_NONBLOCK|os.O_CLOEXEC)
    signal.set_wakeup_fd(wake[1])
    timer=QSocketNotifier(wake[0],QSocketNotifier.Type.Read)
    timer.activated.connect(lambda *_:os.read(wake[0],4096))
    app.aboutToQuit.connect(lambda:appui.display(False))
if __name__=='__main__':
    initialize()
    result=app.exec()
    win.deleteLater();engine.deleteLater()
    from PyQt6 import sip
    sip.delete(engine)
    sys.exit(result)
