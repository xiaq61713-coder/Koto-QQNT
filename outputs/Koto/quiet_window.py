"""Bounded visual transition for a user-requested QQ action. Never used for polling."""
import ctypes as c
from ctypes import wintypes as w
import os, sys, time, subprocess
from pathlib import Path

ui=c.WinDLL('user32',use_last_error=True)
ui.GetForegroundWindow.restype=w.HWND
ui.GetWindowThreadProcessId.argtypes=[w.HWND,c.POINTER(w.DWORD)]
ui.GetLayeredWindowAttributes.argtypes=[w.HWND,c.POINTER(w.DWORD),c.POINTER(c.c_ubyte),c.POINTER(w.DWORD)]
ui.SetLayeredWindowAttributes.argtypes=[w.HWND,w.DWORD,c.c_ubyte,w.DWORD]
ui.ShowWindowAsync.argtypes=[w.HWND,c.c_int]
ui.SetForegroundWindow.argtypes=[w.HWND]
ui.IsIconic.argtypes=[w.HWND]
ui.IsWindowVisible.argtypes=[w.HWND]

def pid(h):
    out=w.DWORD()
    if h:ui.GetWindowThreadProcessId(h,c.byref(out))
    return out.value

def alpha(h):
    key=w.DWORD();a=c.c_ubyte();flags=w.DWORD()
    if ui.GetLayeredWindowAttributes(h,c.byref(key),c.byref(a),c.byref(flags)) and flags.value==2 and not key.value:
        return a.value

def until(fn,seconds=.5):
    end=time.monotonic()+seconds
    while not fn():
        if time.monotonic()>end:return False
        time.sleep(.012)
    return True

def recover(h,expected,previous,app):
    if pid(h)!=expected or alpha(h)!=0:return
    if ui.GetForegroundWindow()==h and pid(previous)==app and ui.IsWindowVisible(previous) and not ui.IsIconic(previous):
        ui.SetForegroundWindow(previous)
        until(lambda:ui.GetForegroundWindow()!=h,.08)
    if not ui.IsIconic(h):
        ui.ShowWindowAsync(h,6)
        until(lambda:ui.IsIconic(h),.65)
    # Keep alpha at zero through the minimize transition.
    time.sleep(.20)
    if pid(h)==expected and alpha(h)==0:
        ui.SetLayeredWindowAttributes(h,0,255,2)

def watchdog(h,expected,previous,app):
    # Separate, short-lived recovery process. Receives only numeric window/process IDs.
    import threading
    done=threading.Event()
    def read():
        try:os.read(sys.stdin.fileno(),1)
        finally:done.set()
    threading.Thread(target=read,daemon=True).start()
    sys.stdout.buffer.write(b'+');sys.stdout.buffer.flush()
    done.wait(7)
    recover(h,expected,previous,app)

class Unavailable(Exception):pass

class QuietWindow:
    def __init__(self,snap):
        self.s=snap
        self.h=snap.hwnd
        self.previous=ui.GetForegroundWindow()
        self.guard=None
        self.armed=False
        self.active=False
        self.deadline=0
    def __enter__(self):
        h=self.h
        if not self.previous or pid(self.previous)!=os.getpid() or pid(h)!=self.s.pid or not ui.IsWindowVisible(h):
            raise Unavailable('请在 Koto 窗口中操作')
        if not ui.IsIconic(h):
            if self.s.minimized:raise Unavailable('QQ 窗口状态已改变，请重试')
            return self
        if alpha(h)!=255:raise Unavailable('当前 QQ 不支持透明操作，已保持收起')
        try:
            self.guard=subprocess.Popen([sys.executable,'-B','-I',str(Path(__file__).resolve()),str(h),str(self.s.pid),str(self.previous),str(os.getpid())],
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
            if self.guard.stdout.read(1)!=b'+':raise Unavailable('恢复保护未启动，已取消操作')
            self.deadline=time.monotonic()+5
            if pid(h)!=self.s.pid or not ui.IsIconic(h) or alpha(h)!=255 or ui.GetForegroundWindow()!=self.previous:
                raise Unavailable('窗口已切换，已取消操作')
            self.armed=True
            if not ui.SetLayeredWindowAttributes(h,0,0,2) or alpha(h)!=0:raise Unavailable('QQ 无法透明操作，已保持收起')
            # Reattach the renderer before taking focus. Resolve the target while Koto still owns input.
            ui.ShowWindowAsync(h,4)
            if not until(lambda:not ui.IsIconic(h),.7) or not self.ready():raise Unavailable('QQ 暂未就绪')
            return self
        except BaseException:
            self.close()
            raise
    def ready(self):
        if pid(self.h)!=self.s.pid or ui.IsIconic(self.h) or not ui.IsWindowVisible(self.h):return False
        if not self.armed:return ui.GetForegroundWindow() in (self.previous,self.h)
        return (time.monotonic()<self.deadline and self.guard.poll() is None and alpha(self.h)==0
                and ui.GetForegroundWindow()==(self.h if self.active else self.previous))
    def activate(self):
        if not self.ready():return False
        if not self.armed or self.active:return True
        ui.SetForegroundWindow(self.h)
        self.active=True
        if not until(lambda:ui.GetForegroundWindow()==self.h,.23):return False
        time.sleep(.045)
        return self.ready()
    def return_input(self):
        if self.armed and self.active and ui.GetForegroundWindow()==self.h and pid(self.previous)==os.getpid() and not ui.IsIconic(self.previous):
            ui.SetForegroundWindow(self.previous)
            if until(lambda:ui.GetForegroundWindow()==self.previous,.09):self.active=False
    def release(self):
        if self.armed:
            recover(self.h,self.s.pid,self.previous,os.getpid())
            self.armed=False
    def close(self):
        try:self.release()
        finally:
            if self.guard:
                self.guard.stdin.close()
                self.guard.stdout.close()
                try:self.guard.wait(timeout=.45)
                except subprocess.TimeoutExpired:pass
                self.guard=None
    def __exit__(self,*exc):self.close()

if __name__=='__main__':
    watchdog(*map(int,sys.argv[1:]))
