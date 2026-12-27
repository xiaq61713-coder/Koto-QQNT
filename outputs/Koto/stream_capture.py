"""Reuse one capture for image bursts, release after idle or a window change."""
import threading,subprocess,json,struct,sys,time
from pathlib import Path
from PySide6.QtGui import QImage

class Capture:
    def __init__(self):
        self.proc=None;self.h=None;self.lock=threading.Lock();self.timer=None
    def close(self):
        with self.lock:self._stop()
    def _stop(self):
        if self.timer:self.timer.cancel();self.timer=None
        p=self.proc;self.proc=None
        if p:
            try:
                p.stdin.close()
                p.wait(.35)
            except (OSError,subprocess.TimeoutExpired):
                p.kill();p.wait()
            finally:p.stdout.close()
    def expire(self,p):
        with self.lock:
            if p is self.proc and self.timer is threading.current_thread():self._stop()
    def read(self,h,boxes):
        with self.lock:
            if self.timer:self.timer.cancel()
            if self.h!=h or not self.proc or self.proc.poll() is not None:
                self._stop()
                self.h=h;self.requests=0
                self.proc=subprocess.Popen([sys.executable,'-B','-I',str(Path(__file__).with_name('stream_crop_worker.py')),str(h)],
                    stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
            p=self.proc;self.requests+=1
            watchdog=threading.Timer(2,p.kill);watchdog.daemon=True;watchdog.start()
            try:
                p.stdin.write(json.dumps(list(boxes.values())).encode()+b'\n');p.stdin.flush()
                result={}
                for key,(x,y,r,b) in boxes.items():
                    size=struct.unpack('<I',p.stdout.read(4))[0]
                    if not size:continue
                    if size!=(r-x)*(b-y)*4:raise ValueError('unexpected crop size')
                    data=p.stdout.read(size)
                    if len(data)!=size:raise EOFError
                    result[key]=QImage(data,r-x,b-y,(r-x)*4,QImage.Format_RGB32).copy()
                if not result or self.requests>=32:self._stop()
                return result
            except Exception:
                self._stop();raise
            finally:
                watchdog.cancel()
                if self.proc:
                    self.timer=threading.Timer(1.2,self.expire,(p,));self.timer.daemon=True;self.timer.start()
session=Capture()
crops=session.read
