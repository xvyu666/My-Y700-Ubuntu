# SPDX-License-Identifier: GPL-3.0-only
"""A single opt-in vertical pointer wheel. No synthetic buttons or keystrokes."""
import sys,time,math,dbus
from pathlib import Path
from PyQt6.QtCore import QObject,pyqtSlot as slot,pyqtSignal as Signal,QProcess,QTimer,Qt
ROOT=Path(__file__).resolve().parent
class Wheel(QObject):
    state=Signal(str)
    hint=Signal(str)
    closed=Signal()
    def __init__(self,side):
        super().__init__();self.s=side;self.active=False;self.ready=False;self.owner=''
        self.pos=None;self.target=None;self.dim=None;self.pageScale=1.;self.hit=False;self.confirmed=False;self.pid=0
        self.proc=None;self.buf=b'';self.generation=0
        self.anim=QTimer(self);self.anim.setTimerType(Qt.TimerType.PreciseTimer)
        self.anim.setInterval(16);self.anim.timeout.connect(self.frame)
        self.deadline=QTimer(self);self.deadline.setSingleShot(True)
        self.deadline.timeout.connect(lambda:self.fail('滚轮连接超时，请重试'))
        self.resetMotion()
    def monitor(self,on):
        key='y700-wheel-focus'
        api=self.s.interface('org.kde.KWin','/Scripting','org.kde.kwin.Scripting')
        if api.isScriptLoaded(key,timeout=.7):api.unloadScript(key,timeout=.7)
        if not on:return
        self.owner=self.s.bus.get_name_owner('org.kde.KWin')
        sid=api.loadScript(str(ROOT/'wheel-watch.js'),key,timeout=.8)
        if sid<0:raise ValueError()
        self.s.interface('org.kde.KWin','/Scripting/Script'+str(sid),'org.kde.kwin.Script').run(timeout=1)
    def lock(self,locked):
        if locked and self.active:self.close();self.closed.emit()
    def fail(self,msg):
        if self.active:
            self.close();self.closed.emit();self.s.ui.alert(msg)
    @slot()
    def start(self):
        if self.active:return
        self.active=True;self.state.emit('waiting');self.buf=b''
        self.pos=self.target=None;self.hit=False;self.confirmed=False
        p=self.proc=QProcess(self)
        p.readyReadStandardOutput.connect(lambda:self.read(p))
        p.finished.connect(lambda *_:self.ended(p))
        p.errorOccurred.connect(lambda *_:self.ended(p))
        self.deadline.start(75000)
        p.start('/usr/bin/python3',['-u',str(ROOT/'wheel_portal.py')])
    def ended(self,p):
        if p==self.proc:self.fail('指针授权已结束')
        p.deleteLater()
    def read(self,p):
        if self.proc!=p:return
        self.buf+=bytes(p.readAllStandardOutput())
        while self.active and p is self.proc and b'\n' in self.buf:
            msg,self.buf=self.buf.split(b'\n',1)
            parts=msg.decode().split()
            if not parts:continue
            if parts[0]=='ready':
                screen=self.s.app.primaryScreen().geometry()
                self.dim=tuple(map(int,parts[3:5]))
                if tuple(map(int,parts[1:3]))!=(0,0) or self.dim!=(screen.width(),screen.height()) or len(self.s.app.screens())!=1:
                    self.fail('请在平板单屏下打开滚轮');return
                try:self.monitor(True)
                except (dbus.DBusException,ValueError):self.fail('无法检测前台窗口');return
                hz=self.s.app.primaryScreen().refreshRate()
                self.anim.setInterval(max(8,min(16,int(1000./max(1,hz)))))
                self.deadline.stop();self.ready=True;self.state.emit('pick')
            elif parts[0] in ('layout','pause'):self.fail('显示区域已变化，请重开滚轮')
            elif parts[0]=='denied':self.fail('未授予指针权限')
            else:self.fail('滚轮连接失败')
    @slot()
    def close(self):
        if not self.active:return
        self.abort();self.generation+=1
        self.active=self.ready=self.confirmed=False;self.deadline.stop()
        self.owner='';self.target=self.pos=None
        p=self.proc;self.proc=None
        if p:
            p.closeWriteChannel()
            if self.s.app.closingDown():p.waitForFinished(500)
        try:self.monitor(False)
        except dbus.DBusException:pass
        self.state.emit('off')
    def cleanup(self):
        if self.active:
            p=self.proc
            self.close()
            if p:p.waitForFinished(850)
        else:
            try:self.monitor(False)
            except dbus.DBusException:pass
    def report(self,sender,info):
        if not self.active or sender!=self.owner:return
        try:reset,x,y,ok,self.pid=map(int,info.split())
        except ValueError:return
        self.pos=(x,y);self.hit=bool(ok)
        if reset and self.target:
            self.lose('窗口已变化，请点准星重新定位')
        elif self.target and self.confirmed and not self.onTarget():
            self.abort()
    def onTarget(self):
        return self.pos and self.target and self.hit and abs(self.pos[0]-self.target[0])<=1 and abs(self.pos[1]-self.target[1])<=1
    def lose(self,msg):
        self.abort();self.target=None;self.confirmed=False;self.generation+=1
        self.state.emit('lost');self.hint.emit(msg)
    @slot()
    def invalidate(self):
        if self.active and self.target:self.lose('目标被遮挡，请重新定位')
    @slot(int,int)
    def choose(self,x,y):
        if not self.ready or not (0<=x<self.dim[0] and 0<=y<self.dim[1]):return
        self.abort();self.generation+=1;g=self.generation
        self.target=(x,y);self.confirmed=False
        def move():
            if g==self.generation:self.write('p %d %d'%self.target)
        def verify():
            if g!=self.generation:return
            if self.onTarget():self.confirmed=True;self.state.emit('linked')
            else:self.lose('请点选当前窗口内的正文区域')
        QTimer.singleShot(85,move)
        QTimer.singleShot(215,verify)
    def write(self,line):
        if self.ready and self.proc and self.proc.bytesToWrite()<512:
            self.proc.write((line+'\n').encode())
    def resetMotion(self):
        self.anim.stop();self.delta=0.;self.speed=0.;self.hold=0;self.ticks=0;self.dist=0
        self.down=False;self.drag=False;self.sending=False;self.tail=0.;self.page=0.;self.endAt=0.
    @slot()
    def abort(self):
        if self.sending:self.write('e')
        self.resetMotion()
    def check(self):
        if not self.confirmed or not self.target:
            self.hint.emit('点顶部准星，选定滚动区域');return False
        self.abort()
        if not self.onTarget():self.write('p %d %d'%self.target)
        self.endAt=time.monotonic()+.14
        return True
    @slot(float,int,int,bool)
    def press(self,y,direction,speed,inertia):
        if not self.check():return
        self.down=True;self.y=self.base=y;self.begin=self.last=time.monotonic()
        self.speedFactor=(.68,1.,1.55)[min(2,max(0,speed))]
        self.inertia=inertia;self.sign=direction
        self.prev=self.last;self.anim.start()
    @slot(float)
    def move(self,y):
        if not self.down:return
        if not self.drag and abs(y-self.base)<5:return
        now=time.monotonic();dt=max(.006,min(.09,now-self.last))
        if not self.drag:self.drag=True;self.hold=0;self.y=self.base+math.copysign(4,y-self.base)
        diff=y-self.y
        if abs(diff)<.01:return
        self.last=now;self.y=y
        if self.speed*diff<0:self.speed=0;self.delta=0
        a=1-math.exp(-dt/.038)
        self.speed+=a*(max(-1800,min(1800,diff/dt))-self.speed)
        factor=.20+.70*min(1.,abs(self.speed)/900)
        if self.s.shortcuts.role==1:factor*=.39
        self.delta+=self.sign*diff*factor*self.speedFactor
        self.delta=max(-60,min(60,self.delta))
    @slot(int)
    def zone(self,z):
        if self.down and not self.drag:self.hold=z
    @slot()
    def release(self):
        if not self.down:return
        self.down=False
        if not self.drag and not self.ticks and self.hold:self.dist=self.hold*120
        if self.drag and self.inertia and abs(self.speed)>380 and time.monotonic()-self.last<.07:
            self.tail=self.sign*self.speed*(.16 if self.s.shortcuts.role==1 else .42)*self.speedFactor
        self.hold=0;self.frame()
    @slot(int,int)
    def turn(self,n,tune):
        self.pageScale=(.66,1.,1.45)[min(2,max(0,tune))]
        if self.check():
            ratio={1:.044,2:.085,3:.104,4:.091}.get(self.s.shortcuts.role,.106)
            self.page=n*max(22,min(130,self.dim[1]*ratio))*self.pageScale
            self.begin=self.prev=time.monotonic();self.anim.start()
    def frame(self):
        now=time.monotonic()
        if not self.onTarget():
            if now>self.endAt:self.lose('滚动位置已改变，请重新选定')
            return
        if self.down and now-self.begin>30:self.abort();return
        dt=min(.04,now-self.prev);self.prev=now
        if self.hold and now-self.begin>.34:
            self.ticks+=1;self.delta+=self.hold*dt*min(130,50+50*(now-self.begin-.34))*self.speedFactor*(.40 if self.s.shortcuts.role==1 else 1.)
        if self.page:
            f=min(1,(now-self.begin)/.205)
            goal=self.page*f*f*(3-2*f)
            self.delta+=goal-self.dist;self.dist=goal
            if f==1:self.page=self.dist=0
        elif self.dist:
            if self.s.shortcuts.role==1:self.delta+=self.dist/36.
            else:self.write('d %d %d %d'%(*self.target,self.dist))
            self.dist=0
        if self.tail:
            self.delta+=self.tail*dt;self.tail*=math.exp(-dt/.105)
            if abs(self.tail)<7:self.tail=0
        d=math.trunc(self.delta*12)/12
        if d:
            self.write('s %d %d %.5f'%(*self.target,d));self.delta-=d;self.sending=True
        if not (self.down or self.page or self.tail):self.abort()
