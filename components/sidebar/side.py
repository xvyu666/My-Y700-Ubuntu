#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-only
"""Y700 edge controls. Session-only, no global input interception."""
import os,sys,signal,time
from pathlib import Path
os.environ.update(QT_QPA_PLATFORM='wayland',QT_WAYLAND_SHELL_INTEGRATION='layer-shell',
                  QT_IM_MODULE='compose',QT_QUICK_CONTROLS_STYLE='Basic')
from PyQt6.QtCore import (QObject,pyqtSignal as Signal,pyqtSlot as slot,QTimer,QUrl,
                         QSettings,QMargins,QProcess,QSocketNotifier,QFileSystemWatcher)
from PyQt6.QtGui import QGuiApplication,QRegion
from PyQt6.QtQml import QQmlApplicationEngine
from PyQt6.QtQuick import QQuickWindow
import dbus,dbus.service,dbus.mainloop.glib
from PyQt6.QtCore import QEvent
import power
from deck import Deck
from sidewheel import Wheel

ROOT=Path(__file__).resolve().parent
SIDE='org.y700.Side'
TOP='org.y700.HideTop'
SAVE='org.y700.PowerSave'
KB='fyi.fortime.Fcitx5Osk'
KP='/fyi/fortime/Fcitx5Osk/Controller'
KI=KB+'.Controller1'
EXT='org.y700.Typing1'
PROP='org.freedesktop.DBus.Properties'
KWIN='org.kde.KWin'
UP='org.freedesktop.UPower'
BAT='/org/freedesktop/UPower/devices/DisplayDevice'
MODES=['save','balanced','fast']
def claim(name):
    return bus.request_name(name,dbus.bus.NAME_FLAG_DO_NOT_QUEUE) in (1,4)
def interface(name,path,iface):
    return dbus.Interface(bus.get_object(name,path,introspect=False),iface)
def notify(msg):
    QProcess.startDetached('/usr/bin/notify-send',['-a','Y700','-t','2300','Y700 侧栏',str(msg)])

class PanelTaps(QObject):
    """Observe the whole window before QML hit testing, including empty space and popups."""
    edges=frozenset((QEvent.Type.TouchBegin,QEvent.Type.TouchEnd,QEvent.Type.TouchCancel,
                     QEvent.Type.TabletPress,QEvent.Type.TabletRelease,
                     QEvent.Type.MouseButtonPress,QEvent.Type.MouseButtonRelease,
                     QEvent.Type.MouseButtonDblClick))
    last=0.
    def eventFilter(self,obj,event):
        if event.type() in self.edges:self.last=time.monotonic()
        return False
class Menu(dbus.service.Object):
    @dbus.service.method(SIDE,in_signature='d',out_signature='b',async_callbacks=('reply','error'))
    def IsPanelTap(self,down,reply,error):
        # A Wayland touch and the keyboard's raw D/U can arrive in either order.
        # Complete after the pending window events, without sending input coordinates.
        QTimer.singleShot(10,lambda:reply(bool(guard.last>=float(down)-.055)))
    @dbus.service.method(SIDE,in_signature='s',sender_keyword='sender')
    def WheelState(self,info,sender=None):
        wheel.report(sender,str(info))
    @dbus.service.method(SIDE,in_signature='s',sender_keyword='sender')
    def Category(self,role,sender=None):
        if sender==bus.get_name_owner(KWIN):shortcuts.category(str(role))
    @dbus.service.method(SIDE,out_signature='i')
    def ActiveGroup(self):return shortcuts.role
    @dbus.service.method(SIDE,in_signature='s')
    def Open(self,page):
        if page=='top':ui.setTop(True)
        elif page in ('settings','panel','compact','edge','shortcuts'):ui.open.emit(str(page))
    @dbus.service.method(SIDE,out_signature='s')
    def Status(self):
        return '%s %s %s %s %s'%(win.property('view'),ui.mode,ui.top,ui.kb,ui.desktop)

class Controls(QObject):
    orientation=Signal(int,bool)
    keyboard=Signal(bool,int,int,int,int)
    voice=Signal(str)
    home=Signal(bool)
    bar=Signal(bool)
    open=Signal(str)
    profile=Signal(int,bool)
    charge=Signal(int,bool)
    toast=Signal(str)
    def __init__(self):
        super().__init__()
        self.config=QSettings('Y700','Side')
        self.kb=False;self.stage='';self.desktop=False;self.top=True
        self.waiting=False;self.switching=False;self.pendingTop=False;self.last={}
        self.mode=MODES.index(power.saved())
        self.exec=QProcess(self)
        self.exec.finished.connect(self.done)
        self.exec.errorOccurred.connect(self.failure)
        self.battery=-1;self.ac=False
        self.setupRotation()
        bus.add_signal_receiver(self.geo,'Geometry',EXT,bus_name=KB,path=KP)
        bus.add_signal_receiver(self.vstate,'VoiceChanged',EXT,bus_name=KB,path=KP)
        bus.add_signal_receiver(self.alert,'Alert',EXT,bus_name=KB,path=KP)
        bus.add_signal_receiver(self.props,'PropertiesChanged',PROP,bus_name=KB,path=KP)
        bus.add_signal_receiver(self.desks,'showingDesktopChanged',KWIN,bus_name=KWIN,path='/KWin')
        bus.add_signal_receiver(self.owner,'NameOwnerChanged','org.freedesktop.DBus',arg0=KB)
        system.add_signal_receiver(self.batteryEvent,'PropertiesChanged',PROP,bus_name=UP,path=BAT)
        system.add_signal_receiver(self.batteryEvent,'PropertiesChanged',PROP,bus_name=UP,path='/org/freedesktop/UPower')
        system.add_signal_receiver(self.resume,'PrepareForSleep','org.freedesktop.login1.Manager',
                                   bus_name='org.freedesktop.login1',path='/org/freedesktop/login1')
    @slot(int,int,int,int,result=QMargins)
    def margins(self,a,b,c,d):return QMargins(a,b,c,d)
    @slot(str,int,result=int)
    def get(self,k,n):return self.config.value(k,n,type=int)
    @slot(str,int)
    def put(self,k,n):self.config.setValue(k,n);self.config.sync()
    @slot(str,int)
    def savePosition(self,key,fine):
        if key not in ('landscape','portrait'):return
        fine=max(0,min(10000,fine))
        self.config.setValue(key,(fine+50)//100)
        self.config.setValue(key+'Fine',fine)
        self.config.sync()
    def ready(self):
        self.refresh()
    def resume(self,asleep):
        if not asleep:QTimer.singleShot(1400,self.ready)
    def owner(self,name,prev,new):
        if new:QTimer.singleShot(120,self.keyboardState)
        else:self.geo(False,0,0,0,0);self.vstate('')
    def alert(self,msg):
        self.toast.emit(str(msg))
    def geo(self,v,x,y,w,h):
        self.kb=bool(v)
        self.keyboard.emit(bool(v),int(x),int(y),int(w),int(h))
    def vstate(self,v):
        self.stage=str(v);self.voice.emit(self.stage)
    def props(self,iface,values,invalid):
        if iface==KI and 'Visible' in values:QTimer.singleShot(65,self.keyboardState)
    def desks(self,v):
        self.desktop=bool(v)
        self.home.emit(self.desktop)
    def keyboardState(self):
        try:
            if not bus.name_has_owner(KB):raise dbus.DBusException()
            try:
                s=interface(KB,KP,EXT).State(timeout=.6)
                self.geo(*s[:5]);self.vstate(s[5])
            except dbus.DBusException:
                self.geo(interface(KB,KP,PROP).Get(KI,'Visible',timeout=.6),0,0,0,0)
            return True
        except dbus.DBusException:
            self.geo(False,0,0,0,0);return False
    def deskState(self):
        try:self.desks(interface(KWIN,'/KWin',PROP).Get(KWIN,'showingDesktop',timeout=.6))
        except dbus.DBusException:return False
        return True
    def batt(self,first=False):
        try:
            v=dbus.Interface(system.get_object(UP,BAT,introspect=False),PROP).GetAll(UP+'.Device',timeout=.75)
            onBattery=dbus.Interface(system.get_object(UP,'/org/freedesktop/UPower',introspect=False),PROP).Get(UP,'OnBattery',timeout=.75)
            self.level(int(v['Percentage']),not onBattery,first)
        except (dbus.DBusException,KeyError):pass
    def level(self,n,ac,manual):
        old,plug=self.battery,self.ac
        self.battery=n;self.ac=ac
        self.charge.emit(n,ac)
        if manual or old<0 or self.switching:return
        # Edge-triggered rules allow a manual override even below 20%.
        if not ac and 0<n<=20 and (old>20 or plug) and self.get('low',0):self.setMode(0)
        elif ac and not plug and self.get('plug',0):self.setMode(2)
        elif plug and not ac and self.get('plug',0) and self.mode==2:self.setMode(1)
    def batteryEvent(self,iface,values,invalid):
        if 'Percentage' in values or 'State' in values or 'OnBattery' in values:self.batt()
    @slot()
    def refresh(self):
        self.keyboardState(); self.deskState(); self.batt(True)
        self.rotationStatus()
        self.bar.emit(self.top)
        self.profile.emit(self.mode,self.switching)
    @slot(int)
    def setMode(self,index):
        if self.switching or index not in (0,1,2):return
        if not Path('/usr/local/libexec/my-y700-limits').is_file():
            self.alert('未安装可选的性能控制工具');return
        self.switching=True;self.target=index
        self.profile.emit(self.mode,True)
        self.exec.start('/usr/bin/python3',[str(ROOT/'power.py'),MODES[index]])
    def failure(self,*args):
        if self.switching:
            self.switching=False
            print('power error',bytes(self.exec.readAllStandardError()).decode()[-500:],file=sys.stderr,flush=True)
            self.profile.emit(self.mode,False)
            self.alert('能效切换未完成，请重试')
    def done(self,rc,*args):
        if rc!=0:self.failure();return
        self.switching=False
        self.mode=self.target
        if not self.mode:claim(SAVE)
        else:bus.release_name(SAVE)
        self.profile.emit(self.mode,False)
    def setTop(self,show):
        if self.pendingTop:return
        self.pendingTop=True
        if show:bus.release_name(TOP)
        elif not claim(TOP):
            self.pendingTop=False;self.alert('顶栏已由其他工具控制');return
        self.checkTop(show,6)
    def checkTop(self,show,retries):
        # Verify the compositor's reserved area, not just the requested visibility.
        try:
            region=interface('org.kde.plasmashell','/StrutManager','org.kde.PlasmaShell.StrutManager').availableScreenRect('DSI-1',timeout=.5)
            actual=int(region[1])>0
        except dbus.DBusException:actual=None
        if actual==show:
            self.top=show;self.bar.emit(show);self.pendingTop=False;return
        if retries:
            QTimer.singleShot(155,lambda:self.checkTop(show,retries-1));return
        bus.release_name(TOP)
        self.pendingTop=False;self.top=True;self.bar.emit(True)
        self.alert('顶栏没有响应，已请求恢复')
    def keyboardSet(self,want,retries=9):
        if not bus.name_has_owner(KB):
            if retries==9:QProcess.startDetached('/usr/bin/systemctl',['--user','start','my-y700-keyboard.service'])
            if retries:
                QTimer.singleShot(250,lambda:self.keyboardSet(want,retries-1));return
            self.waiting=False;self.alert('键盘服务未启动');return
        try:
            interface(KB,KP,KI).ChangeVisible(bool(want),timeout=.8)
            QTimer.singleShot(265,lambda:self.checkKB(want,True))
        except dbus.DBusException:
            self.waiting=False;self.alert('键盘没有响应，请重试')
    def checkKB(self,want,retry):
        self.keyboardState()
        if self.kb!=want:
            if retry:
                QTimer.singleShot(340,lambda:self.checkKB(want,False));return
            self.alert('请点选输入框，再切换键盘')
        self.waiting=False
    def setupRotation(self):
        self.policy=-1
        self.rotationBusy=False
        self.rotationQueued=False
        self.rotationReader=QProcess(self)
        self.rotationReader.finished.connect(self.rotationRead)
        self.rotationReader.errorOccurred.connect(self.rotationError)
        self.displayPath=str(Path.home()/'.config/kwinoutputconfig.json')
        self.watch=QFileSystemWatcher(self)
        self.watch.fileChanged.connect(lambda *_:QTimer.singleShot(320,self.rotationStatus))
        self.rotationStatus()
    def rotationStatus(self):
        if self.displayPath not in self.watch.files() and Path(self.displayPath).exists():
            self.watch.addPath(self.displayPath)
        if not self.rotationBusy and self.rotationReader.state()==QProcess.ProcessState.NotRunning:
            self.runRotation('status')
    def runRotation(self,operation):
        self.rotationOp=operation
        self.rotationReader.start('/usr/bin/timeout',['5',str(ROOT/'rotation'),'status' if operation=='verify' else operation])
    def toggleRotation(self):
        if self.rotationBusy:return
        self.rotationBusy=True
        self.orientation.emit(self.policy,True)
        if self.rotationReader.state()!=QProcess.ProcessState.NotRunning:
            self.rotationQueued=True
        else:self.runRotation('toggle')
    def rotationError(self,*args):
        if self.rotationBusy:self.alert('方向切换失败，请重试')
        self.rotationBusy=False;self.rotationQueued=False
        self.orientation.emit(self.policy,False)
    def rotationRead(self,rc,*args):
        raw=bytes(self.rotationReader.readAllStandardOutput()).split()
        self.rotationReader.readAllStandardError()
        if self.rotationQueued:
            self.rotationQueued=False;self.runRotation('toggle');return
        if rc or len(raw)!=2 or raw[0] not in (b'0',b'1',b'2'):
            self.rotationError();return
        value,angle=map(int,raw)
        if self.rotationOp=='toggle':
            self.targetPolicy=value;self.targetAngle=angle
            QTimer.singleShot(190,lambda:self.runRotation('verify'))
            return
        self.policy=value;self.rotationBusy=False
        self.orientation.emit(value,False)
        if self.rotationOp=='verify':
            if value!=self.targetPolicy or (value==0 and angle!=self.targetAngle):
                self.alert('请检查当前屏幕方向')
            else:self.alert('已锁定当前方向' if value==0 else '已恢复自动旋转')
    @slot(str)
    def act(self,k):
        if k not in ('finish','cancel'):
            now=time.monotonic()
            if now-self.last.get(k,0)<.24:return
            self.last[k]=now
        if k=='rotation':
            self.toggleRotation();return
        if self.stage and k not in ('finish','cancel','mic'):
            self.alert('请先结束听写');return
        if k=='keys':
            if self.waiting:return
            self.waiting=True
            self.keyboardState()
            self.keyboardSet(not self.kb)
        elif k in ('mic','finish','cancel','start'):
            op=('finish' if self.stage else 'start') if k=='mic' else k
            try:
                msg=interface(KB,KP,EXT).Voice(op,timeout=.95)
                if msg:self.alert(msg)
            except dbus.DBusException:self.alert('请启用 Y700 Plasma 键盘再听写')
        elif k=='top':self.setTop(not self.top)
        elif k=='desk':
            if not self.deskState():self.alert('窗口管理器未连接');return
            want=not self.desktop
            try:interface(KWIN,'/KWin',KWIN).showDesktop(want,reply_handler=lambda:None,error_handler=lambda *_:None)
            except dbus.DBusException:self.alert('桌面切换失败');return
            QTimer.singleShot(430,lambda:self.checkDesk(want))
    def checkDesk(self,want):
        if not self.deskState() or self.desktop!=want:self.alert('桌面状态已变化')
    @slot(str)
    def note(self,s):notify(s)

def initialize():
    global guard,wheel,shortcuts,app,ui,engine,win,bus,system,menu,wake,sn
    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    app=QGuiApplication(sys.argv)
    app.setApplicationName('Y700 Side')
    app.setQuitOnLastWindowClosed(False)
    bus=dbus.SessionBus()
    system=dbus.SystemBus()
    if bus.name_has_owner(SIDE):
        interface(SIDE,'/Side',SIDE).Open('panel')
        raise SystemExit(0)
    ui=Controls()
    engine=QQmlApplicationEngine()
    engine.rootContext().setContextProperty('control',ui)
    shortcuts=Deck(sys.modules[__name__])
    engine.rootContext().setContextProperty('shortcuts',shortcuts)
    wheel=Wheel(sys.modules[__name__])
    engine.rootContext().setContextProperty('wheel',wheel)
    bus.add_signal_receiver(wheel.lock,'ActiveChanged','org.freedesktop.ScreenSaver',bus_name='org.freedesktop.ScreenSaver',path='/ScreenSaver')
    system.add_signal_receiver(wheel.lock,'PrepareForSleep','org.freedesktop.login1.Manager',bus_name='org.freedesktop.login1',path='/org/freedesktop/login1')
    app.aboutToQuit.connect(wheel.cleanup)
    engine.load(QUrl.fromLocalFile(str(ROOT/'Side.qml')))
    if not engine.rootObjects():raise SystemExit(3)
    win=engine.rootObjects()[0]
    # Keep layer-shell stationary. Only the visible capsule or wheel takes input.
    def applyRegion(*_):
        area=QRegion()
        if win.property('view')==1:
            area=QRegion(0,int(win.property('capsuleY')),int(win.property('keySize'))+6,int(win.property('capsuleH')))
        elif win.property('view')==5:
            area=QRegion(0,int(win.property('railY')),int(win.property('railWidth')),int(win.property('railH')))
        if win.mask()!=area:win.setMask(area)
    for change in (win.viewChanged,win.capsuleYChanged,win.capsuleHChanged,win.railYChanged,win.railWidthChanged,win.railHChanged,win.heightChanged):
        change.connect(applyRegion)
    applyRegion()
    guard=PanelTaps(win);win.installEventFilter(guard)
    menu=Menu(bus,'/Side')
    if not claim(SIDE):raise SystemExit(4)
    def compositorChanged(name,old,new):
        wheel.lock(True)
        shortcuts.loaded=False;shortcuts.role=0;shortcuts.serial+=1
        if new:QTimer.singleShot(900,lambda:shortcuts.script(True))
    bus.add_signal_receiver(compositorChanged,'NameOwnerChanged','org.freedesktop.DBus',arg0=KWIN)
    if not wheel.active:wheel.cleanup()
    QTimer.singleShot(350,lambda:shortcuts.script(True))
    app.aboutToQuit.connect(lambda:shortcuts.script(False))
    wake=os.pipe2(os.O_NONBLOCK|os.O_CLOEXEC)
    signal.set_wakeup_fd(wake[1])
    sn=QSocketNotifier(wake[0],QSocketNotifier.Type.Read)
    sn.activated.connect(lambda *_:os.read(wake[0],4096))
    signal.signal(signal.SIGTERM,lambda *_:app.quit())
    QTimer.singleShot(180,ui.ready)
if __name__=='__main__':
    initialize()
    status=app.exec()
    from PyQt6 import sip
    sip.delete(engine)
    sys.exit(status)
