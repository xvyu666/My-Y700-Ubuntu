#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-only
"""Isolated KDE pointer-only portal session. Private pipes, no network or screen capture."""
import dbus,dbus.mainloop.glib,os,sys,secrets,subprocess,signal
from gi.repository import GLib,GLibUnix
from pathlib import Path
dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
bus=dbus.SessionBus()
dest='org.freedesktop.portal.Desktop'
base='/org/freedesktop/portal/desktop'
api=dbus.Interface(bus.get_object(dest,base,introspect=False),'org.freedesktop.portal.RemoteDesktop')
cache=Path.home()/'.local/state/y700-side/wheel.restore'
loop=GLib.MainLoop()
session=None
child=None
def quit(*a):
    loop.quit()
    return False
def fail(*a):
    print('unavailable',flush=True);quit()
def request(method,args,opts,callback):
    tok='y700'+secrets.token_hex(9)
    path=base+'/request/'+bus.get_unique_name()[1:].replace('.','_')+'/'+tok
    def done(code,data):
        if code:
            print('denied',flush=True);quit()
        else:callback(data)
    bus.add_signal_receiver(done,'Response','org.freedesktop.portal.Request',bus_name=dest,path=path)
    opts['handle_token']=tok
    getattr(api,method)(*args,dbus.Dictionary(opts,signature='sv'),reply_handler=lambda *_:None,error_handler=fail)
def created(data):
    global session
    session=dbus.ObjectPath(data['session_handle'])
    bus.add_signal_receiver(quit,'Closed','org.freedesktop.portal.Session',bus_name=dest,path=session)
    opts=dict(types=dbus.UInt32(2),persist_mode=dbus.UInt32(2))
    if cache.exists():opts['restore_token']=cache.read_text().strip()
    request('SelectDevices',[session],opts,lambda _:request('Start',[session,''],{},started))
def started(data):
    global child
    if not int(data.get('devices',0))&2:fail();return
    if data.get('restore_token'):
        cache.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        tmp=cache.with_suffix('.new')
        with open(tmp,'w') as f:f.write(str(data['restore_token']))
        os.replace(tmp,cache)
    try:
        fd=api.ConnectToEIS(session,dbus.Dictionary({},signature='sv'),timeout=4).take()
        child=subprocess.Popen([str(Path(__file__).resolve().with_name('wheel-ei')),str(fd)],pass_fds=[fd],stdin=subprocess.PIPE)
        os.close(fd)
        GLib.child_watch_add(GLib.PRIORITY_DEFAULT,child.pid,quit)
    except Exception as ex:
        print('backend-error',type(ex).__name__,flush=True);quit()
def read(fd,cond):
    buf=os.read(0,4096)
    if not buf:return quit()
    if child:
        try:os.write(child.stdin.fileno(),buf)
        except OSError:return quit()
    return True
os.umask(0o077)
GLib.io_add_watch(0,GLib.IO_IN|GLib.IO_HUP,read)
GLibUnix.signal_add(GLib.PRIORITY_DEFAULT,signal.SIGTERM,quit)
request('CreateSession',[],dict(session_handle_token='ys'+secrets.token_hex(10)),created)
try:loop.run()
finally:
    if child:
        child.stdin.close()
        try:child.wait(timeout=.5)
        except subprocess.TimeoutExpired:child.terminate()
    if session:
        try:bus.get_object(dest,session,introspect=False).Close(dbus_interface='org.freedesktop.portal.Session',timeout=.5)
        except dbus.DBusException:pass
