"""Short-lived WGC worker. Only coordinates and cropped BGRA travel on local pipes."""
import sys,ctypes as c,threading,importlib.util,json,struct
from pathlib import Path
from ctypes import wintypes as w

path=Path(__file__).parent/'graphics'/'windows_capture'/'windows_capture.pyd'
spec=importlib.util.spec_from_file_location('_koto.windows_capture',path)
native=importlib.util.module_from_spec(spec)
spec.loader.exec_module(native)
c.windll.user32.SetProcessDpiAwarenessContext(c.c_void_p(-4))

def origin(h,width,height):
    rect=w.RECT()
    for ok in (lambda:not c.windll.dwmapi.DwmGetWindowAttribute(w.HWND(h),9,c.byref(rect),c.sizeof(rect)),
               lambda:c.windll.user32.GetWindowRect(w.HWND(h),c.byref(rect))):
        if ok() and abs(rect.right-rect.left-width)<=1 and abs(rect.bottom-rect.top-height)<=1:
            return rect.left,rect.top

def serve(h):
    lock=threading.Lock()
    done=threading.Event()
    pending=[]
    def receive(src,length,width,height,stop,timestamp):
        if not pending:return
        with lock:
            if not pending:return
            boxes,result=pending.pop()
            try:
                pitch=src.bytes_per_row
                pos=origin(h,width,height)
                if not pos or pitch*height!=length or pitch<4*width:return
                l,t=pos
                buf=memoryview(src.buffer_view()).cast('B')
                for i,(x,y,r,b) in enumerate(boxes):
                    if l<=x<r<=l+width and t<=y<b<=t+height:
                        start=(x-l)*4
                        result[i]=b''.join(buf[row*pitch+start:row*pitch+start+4*(r-x)] for row in range(y-t,b-t))
            finally:done.set()
    def closed():done.set()
    cap=native.NativeWindowsCapture(receive,closed,False,False,None,None,None,None,None,h)
    ctrl=None
    try:
        for line in sys.stdin.buffer:
            boxes=json.loads(line)
            if not boxes:break
            if len(boxes)>256 or sum((r-x)*(b-y) for x,y,r,b in boxes)>12000000:break
            result=[b'']*len(boxes)
            with lock:
                done.clear();pending.append((boxes,result))
            if ctrl is not None and not done.wait(.09):
                # A static window produces no new frames. Request a fresh first frame.
                ctrl.stop()
                ctrl=None
            if ctrl is None and not done.is_set():ctrl=cap.start_free_threaded()
            if not done.wait(.6):
                with lock:pending.clear()
            for patch in result:
                sys.stdout.buffer.write(struct.pack('<I',len(patch)))
                sys.stdout.buffer.write(patch)
            sys.stdout.buffer.flush()
    finally:
        if ctrl:ctrl.stop()
if __name__=='__main__':serve(int(sys.argv[1]))
