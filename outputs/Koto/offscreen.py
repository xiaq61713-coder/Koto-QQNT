"""Reversible, non-activating QQ placement. No clipping, topmost or focus changes."""
import os,sys,threading,time,subprocess,ctypes as c
from ctypes import wintypes as w
from pathlib import Path
from contextlib import contextmanager
sys.path.insert(0,str(Path(__file__).resolve().parent))
from quiet_window import ui,pid,until,alpha

class Placement(c.Structure):
    _fields_=[('length',w.UINT),('flags',w.UINT),('show',w.UINT),
              ('mini',w.POINT),('maxi',w.POINT),('normal',w.RECT)]
ui.GetWindowRect.argtypes=[w.HWND,c.POINTER(w.RECT)]
ui.SetWindowPos.argtypes=[w.HWND,w.HWND,c.c_int,c.c_int,c.c_int,c.c_int,w.UINT]
ui.GetWindowPlacement.argtypes=[w.HWND,c.POINTER(Placement)]
ui.SetWindowPlacement.argtypes=[w.HWND,c.POINTER(Placement)]
ui.SetThreadDpiAwarenessContext.argtypes=[w.HANDLE]
ui.SetThreadDpiAwarenessContext.restype=w.HANDLE
ui.IsZoomed.argtypes=[w.HWND]
@contextmanager
def pixels():
    old=ui.SetThreadDpiAwarenessContext(-4)
    try:yield
    finally:
        if old:ui.SetThreadDpiAwarenessContext(old)
def desktop():
    x,y,wid,hei=[ui.GetSystemMetrics(i) for i in (76,77,78,79)]
    return x,y,x+wid,y+hei
def rect(h):
    b=w.RECT()
    if not ui.GetWindowRect(h,c.byref(b)):return (0,0,0,0)
    return b.left,b.top,b.right,b.bottom
def placement(h):
    p=Placement();p.length=c.sizeof(p)
    if ui.GetWindowPlacement(h,c.byref(p)):return p
def outside(h):
    if ui.IsIconic(h):return False
    x,y,r,b=rect(h);l,t,right,bottom=desktop()
    return r-x>260 and b-y>230 and (r<=l or x>=right or b<=t or y>=bottom)
def move(h,x,y):
    # SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_NOOWNERZORDER.
    return ui.SetWindowPos(h,None,x,y,0,0,0x215)
def frame(h):
    x,y,r,b=rect(h)
    return not ui.IsIconic(h) and r-x>260 and b-y>230 and x>-31000
def mask(h,a):
    return ui.SetLayeredWindowAttributes(h,0,a,2) and alpha(h)==a
def restore(h,expected,saved,origin,show=False):
    if pid(h)!=expected:return
    try:
        if not ui.IsWindowVisible(h) or ui.IsIconic(h):
            if saved:
                saved.show=(4 if show else 7) if ui.IsWindowVisible(h) else 0
                ui.SetWindowPlacement(h,c.byref(saved))
            return
        show=show or ui.GetForegroundWindow()==h
        if not show and alpha(h)==255:mask(h,0)
        if origin:move(h,origin[0],origin[1])
        if outside(h) and saved:
            saved.show=4 if show else 7
            ui.SetWindowPlacement(h,c.byref(saved))
        if not show and ui.GetForegroundWindow()!=h and not ui.IsIconic(h):
            ui.ShowWindowAsync(h,7)
            until(lambda:ui.IsIconic(h) or ui.GetForegroundWindow()==h,.8)
            time.sleep(.17)
    finally:
        if pid(h)==expected and alpha(h)==0:mask(h,255)

def hold(h,expected):
    stop=threading.Event();reveal=threading.Event();refresh=threading.Event()
    last=time.monotonic()
    def listen():
        nonlocal last
        try:
            while True:
                data=os.read(sys.stdin.fileno(),128)
                if not data:break
                last=time.monotonic()
                if b'v' in data:reveal.set();break
                if b'r' in data:refresh.set()
        finally:stop.set()
    threading.Thread(target=listen,daemon=True).start()
    saved=placement(h)
    monitors=desktop()
    if (not expected or pid(h)!=expected or not saved or saved.flags&2 or
            not ui.IsIconic(h) or not ui.IsWindowVisible(h) or ui.GetForegroundWindow()==h
            or ui.GetWindowLongW(h,-20)&8 or alpha(h)!=255):return
    origin=None
    try:
        if not mask(h,0) or not ui.IsIconic(h) or stop.is_set():return
        ui.ShowWindowAsync(h,4)
        if not until(lambda:frame(h),1.3) or ui.IsZoomed(h) or ui.GetForegroundWindow()==h:return
        if pid(h)!=expected or alpha(h)!=0:return
        origin=rect(h)
        if outside(h):return
        left,top,right,bottom=monitors
        if not move(h,right+128,origin[1]):return
        time.sleep(.12)
        if not outside(h) or pid(h)!=expected or desktop()!=monitors:return
        if not mask(h,255) or not outside(h):return
        sys.stdout.buffer.write(b'+');sys.stdout.buffer.flush()
        while not stop.wait(.035):
            if (pid(h)!=expected or not ui.IsWindowVisible(h) or ui.IsIconic(h) or
                    ui.GetForegroundWindow()==h or desktop()!=monitors or not outside(h)
                    or time.monotonic()-last>8):break
            if refresh.is_set():
                refresh.clear()
                # A parked renderer can hold an old accessibility tree indefinitely.
                # Do not unmask until non-activated restoration is fully outside.
                if alpha(h)!=255 or not mask(h,0):break
                if ui.GetForegroundWindow()==h or stop.is_set():break
                ui.ShowWindowAsync(h,7)
                if not until(lambda:ui.IsIconic(h),.8):break
                if not ui.IsWindowVisible(h) or pid(h)!=expected or stop.is_set() or alpha(h)!=0:break
                ui.ShowWindowAsync(h,4)
                if not until(lambda:frame(h),1.1) or ui.GetForegroundWindow()==h:break
                if pid(h)!=expected or stop.is_set() or desktop()!=monitors or alpha(h)!=0:break
                if not outside(h) and not move(h,right+128,origin[1]):break
                time.sleep(.085)
                if not outside(h) or pid(h)!=expected or not mask(h,255):break
    finally:
        restore(h,expected,saved,origin,reveal.is_set())

class Offscreen:
    def __init__(self):
        self.proc=None;self.bound=None;self.saved=None;self.retry=0;self.last_refresh=0
    def close(self,show=False):
        p,self.proc=self.proc,None
        if not p:return
        try:
            if show and p.poll() is None:
                p.stdin.write(b'v');p.stdin.flush()
        except OSError:pass
        finally:
            try:p.stdin.close()
            except OSError:pass
            try:p.wait(timeout=2.4)
            except subprocess.TimeoutExpired:pass
            p.stdout.close()
        if self.bound and p.poll() is not None:
            h,expected,_=self.bound
            with pixels():
                if pid(h)==expected and (outside(h) or alpha(h)==0):
                    restore(h,expected,self.saved,None,show)
        self.bound=None;self.saved=None
    def connect(self,s):
        if self.proc or time.monotonic()<self.retry or not s.minimized or not (s.editor or s.list_only) or not s.hwnd:return False
        if pid(s.hwnd)!=s.pid or not ui.IsIconic(s.hwnd):return False
        self.retry=time.monotonic()+15
        with pixels():self.saved=placement(s.hwnd)
        self.bound=(s.hwnd,s.pid,s.renderer)
        try:
            self.proc=subprocess.Popen([sys.executable,'-B','-I',str(Path(__file__).resolve()),str(s.hwnd),str(s.pid)],
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
            if self.proc.stdout.read(1)!=b'+':
                self.close();return False
            self.last_refresh=time.monotonic()
            self.retry=0
            return True
        except Exception:
            self.close();return False
    def pulse(self,command=b'.'):
        if not self.proc:return False
        if self.proc.poll() is None:
            try:
                self.proc.stdin.write(command);self.proc.stdin.flush();return True
            except OSError:pass
        self.close();return False
    def update(self,shots,turning=False):
        if self.proc and not self.pulse():
            self.retry=time.monotonic()+1
            return
        if self.proc:
            if len(shots)!=1 or (shots[0].hwnd,shots[0].pid,shots[0].renderer)!=self.bound:
                self.close();return
            s=shots[0]
            with pixels():
                if ui.GetForegroundWindow()==s.hwnd or (not outside(s.hwnd) and alpha(s.hwnd)!=0):
                    self.close();return
            if not s.background:self.last_refresh=time.monotonic()
            elif time.monotonic()-self.last_refresh>=(4 if turning else 2.5):
                if not self.pulse(b'r'):return
                self.last_refresh=time.monotonic()
        elif len(shots)==1 and self.connect(shots[0]):
            s=shots[0]
        else:return
        s.offscreen=True
        s.minimized=True
if __name__=='__main__':
    with pixels():hold(*map(int,sys.argv[1:]))
