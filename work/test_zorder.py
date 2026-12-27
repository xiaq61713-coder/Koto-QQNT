"""Exercise real Z-order changes on a throwaway top-level host in another process."""
import sys,subprocess,time,ctypes as c
sys.path[:0]=['outputs/Koto','outputs/Koto/lib']
from stream_view import *
from native_app import above
app=QApplication([])
if '--host' in sys.argv:
    w=QWidget(None,Qt.Tool|Qt.FramelessWindowHint|Qt.WindowDoesNotAcceptFocus)
    w.setAttribute(Qt.WA_ShowWithoutActivating);w.resize(500,340);w.move(-15000,-15000);w.show()
    h=int(w.winId());u.SetWindowPos(h,0,-15000,-15000,720,540,0x210)
    print(h,flush=True)
    def watch():
        if not u.IsWindow(h):app.quit()
    q=QTimer();q.timeout.connect(watch);q.start(30)
    QTimer.singleShot(12000,app.quit);app.exec();sys.exit()
host=subprocess.Popen([sys.executable,'-I','-B',__file__,'--host'],stdout=subprocess.PIPE)
h=int(host.stdout.readline())
v=Panel(type('Dummy',(),dict(load=lambda:None,toggle=lambda:None)))
u.SetWindowLongPtrW.argtypes=[wt.HWND,ct.c_int,wt.HWND];u.SetWindowLongPtrW.restype=wt.HWND
try:
    rect=(-14900,-14930,-14350,-14610)
    v.show_at(h,rect);app.processEvents()
    for mode in ('default','owned'):
        losses=0
        for _ in range(30):
            v.show_at(h,rect);app.processEvents()
            if mode=='default':v.set_host(None)
            ok=u.SetWindowPos(h,u.GetWindow(v.handle,3),0,0,0,0,0x13)
            if _==0:print('ok adjacent',ok,u.GetWindow(h,3)==v.handle,u.GetWindow(v.handle,3)==h,frame(h),frame(v.handle))
            time.sleep(.01)
            losses+=int(not above(v.handle,h))
        print(mode,'owner',u.GetWindow(v.handle,4)==h,'occlusions',losses,'of 30',flush=True)
        assert losses==(30 if mode=='default' else 0)
    u.PostMessageW(h,0x0010,0,0)
    for i in range(60):
        app.processEvents();time.sleep(.01)
        if host.poll()!=None:break
    print('host exited',host.poll(),'surface alive',u.IsWindow(v.handle))
finally:
    if u.IsWindow(v.handle):u.SetWindowLongPtrW(v.handle,-8,None);v.close()
    if host.poll() is None:host.terminate()
    host.wait()
