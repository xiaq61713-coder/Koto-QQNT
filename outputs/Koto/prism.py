"""Experimental QQ-only frame compositor. No image files, OCR or input control."""
import sys,time,threading,ctypes as c
from pathlib import Path
home=Path(__file__).resolve().parent
sys.path[:0]=[str(home),str(home/'graphics')]
from native_app import (QApplication, Qt, QTimer, Layer, QPainter, QColor, QRect,
                        QSystemTrayIcon,QMenu,QIcon,logo,frame,u,w,is_qq,owner,
                        hwnd_class,Cache,Translator,allow_cache,typography)
from native_view import Capture,Scene,Span,comtypes
from qq_access import qq_windows
import numpy as np, cv2
from windows_capture import WindowsCapture
from PySide6.QtGui import QImage
from collections import deque
now=time.perf_counter
cv2.setNumThreads(2)

def available(h):
    if not h or not u.IsWindowVisible(h) or u.IsIconic(h):return False
    if h==u.GetForegroundWindow():return True
    l,t,r,b=frame(h)
    if r-l<350 or b-t<220:return False
    pt=w.POINT((l+2*r)//3,(t+b)//2)
    return u.GetAncestor(u.WindowFromPoint(pt),2)==h

def limits(h,width,height):
    rect=w.RECT()
    if not c.windll.dwmapi.DwmGetWindowAttribute(w.HWND(h),9,c.byref(rect),c.sizeof(rect)):
        if abs(rect.right-rect.left-width)<=1 and abs(rect.bottom-rect.top-height)<=1:
            return rect.left,rect.top
    l,t,r,b=frame(h)
    if abs(r-l-width)<=1 and abs(b-t-height)<=1:return l,t

class Stream:
    def __init__(self,h,test=False):
        self.h=h;self.latest=None;self.closed=False;self.serial=0
        self.capture=WindowsCapture(cursor_capture=False,draw_border=False,window_hwnd=h)
        @self.capture.event
        def on_frame_arrived(f,control):
            if self.closed or (not test and not available(h)):return
            pos=limits(h,f.width,f.height)
            if pos is None:return
            t=now()
            pixels=f.frame_buffer.copy()
            self.serial+=1
            self.latest=(self.serial,pos,pixels,t)
        @self.capture.event
        def on_closed():self.closed=True
        self.control=self.capture.start_free_threaded()
    def stop(self):
        self.closed=True;self.latest=None
        threading.Thread(target=self.control.stop,daemon=True).start()

def region(packet,scene):
    _,(l,t),pixels,_=packet
    x,y,r,b=scene.pane
    if x<l or y<t or r-l>pixels.shape[1] or b-t>pixels.shape[0]:return
    return pixels[y-t:b-t,x-l:r-l]

def gray(a):return cv2.cvtColor(a,cv2.COLOR_BGRA2GRAY)

def title_key(packet,sc):
    # Compare a small portion of the title within memory. Never log it.
    _,(l,t),a,_=packet
    x,y,r,_=sc.pane
    if y-t<45 or x<l or r-l>a.shape[1]:return None
    return hash(a[y-t-44:y-t-4,x-l+12:x-l+min(210,(r-x)//2),:3].tobytes())

def merge_tracks(fresh,old):
    # Preserve multiplicity for repeated messages without accumulating
    # a new template for every old position of the same string.
    from collections import Counter
    def key(g):return g.s.src,g.x,g.patch.shape,g.bg.rgb()
    seen=Counter(map(key,fresh))
    out=list(fresh)
    for g in old:
        k=key(g)
        if seen[k]:seen[k]-=1
        else:out.append(g)
    return out[:24]

class Glyph:
    def __init__(self,s,src):
        self.s=s
        x,y,r,b=s.rect
        self.x=x-2;self.y=y-2;self.r=r+2;self.b=b+2
        self.patch=gray(src[self.y:self.b,self.x:self.r])
        # Sample the interior of the source bubble rather than assuming a theme.
        roi=src[self.y:self.b,self.x:self.r]
        color=roi[0,0,:3].astype(int)
        self.bg=QColor(*map(int,color[::-1]))
        self.light=self.bg.lightness()>145
        edges=np.vstack([roi[:,0,:3],roi[:,-1,:3]])
        if np.mean(np.max(abs(edges-color),axis=1)<6)<.86:raise ValueError()
        ink=cv2.absdiff(self.patch,int(self.patch[0,0]))
        if np.count_nonzero(ink>45)<10:raise ValueError()
        self.key=self.patch[:min(40,len(self.patch)),:min(64,self.patch.shape[1])]
        if self.key.std()<8:raise ValueError()
        self.profile=cv2.reduce(self.key,1,cv2.REDUCE_AVG,dtype=cv2.CV_32F)
        self.last=self.y

    def partial(self,image,dy):
        y=self.last+dy
        a=max(0,-y);b=min(len(self.patch),len(image)-y)
        if b-a<max(15,len(self.patch)*.55) or b-a==len(self.patch):return
        ref=self.patch[a:b]
        if ref.std()<12:return
        part=image[y+a:y+b,self.x:self.r]
        if part.shape==ref.shape and cv2.norm(part,ref,cv2.NORM_INF)<=4:return y
    def locate(self,image,used=()):
        col=image[:,self.x:self.x+self.key.shape[1]]
        profile=cv2.reduce(col,1,cv2.REDUCE_AVG,dtype=cv2.CV_32F)
        scores=cv2.matchTemplate(profile,self.profile,cv2.TM_CCOEFF_NORMED)[:,0]
        idx=int(scores.argmax())
        if scores[idx]<.93:return
        # Reject a common prefix when the remaining text differs.
        h,width=self.patch.shape
        candidates=sorted(map(int,np.flatnonzero(scores>=.93)),key=lambda y:abs(y-self.y))[:32]
        if idx not in candidates:candidates.append(idx)
        for y in candidates:
            if (self.x,y) in used:continue
            part=image[y:y+h,self.x:self.r]
            if part.shape!=self.patch.shape:continue
            diff=cv2.absdiff(part,self.patch)
            if cv2.mean(diff)[0]<2.8 and cv2.countNonZero(cv2.threshold(diff,55,255,0)[1])<=max(3,part.size*.007):
                return y

def bind(sc,first,last):
    a=region(first,sc);b=region(last,sc)
    if a is None or b is None:return []
    tracks=[]
    for s in sc.spans:
        x,y,r,d=s.rect
        if min(x,y,a.shape[1]-r,a.shape[0]-d)<2 or r-x<10:continue
        if cv2.norm(a[y:d,x:r],b[y:d,x:r],cv2.NORM_INF)>3:continue
        try:tracks.append(Glyph(s,b))
        except ValueError:pass
    return tracks

class Surface(Layer):
    def __init__(self):
        super().__init__();self.pixels=None;self.count=0;self.lags=deque(maxlen=600)
        self.setWindowFlag(Qt.WindowStaysOnTopHint,False)
        self.handle=int(self.winId())
    def present(self,scene,items):
        h=scene.hwnd;x,y,r,b=scene.pane
        if (not items or not available(h) or frame(h)!=scene.window or
            not (scene.window[0]<=x<r<=scene.window[2] and scene.window[1]<=y<b<=scene.window[3])):
            self.clear();return
        self.owner_hwnd=h;self.data=items
        if not self.isVisible() or self.at!=scene.pane or now()>self.zcheck:
            self.at=scene.pane;self.zcheck=now()+.08
            if not self.isVisible():
                self.show()
            self.handle=int(self.winId())
            # Remain immediately above QQ in the normal (non-topmost) band.
            prev=u.GetWindow(h,3)
            if prev==self.handle:prev=u.GetWindow(prev,3)
            if prev and u.GetWindowLongW(prev,-20)&8:prev=0
            # The first move between monitors can cause WM_DPICHANGED to
            # substitute a size calculated from the old monitor's scale.
            for _ in range(2):
                if not u.SetWindowPos(self.handle,prev or 0,x,y,r-x,b-y,0x210):break
                if max(abs(a-b) for a,b in zip(frame(self.handle),scene.pane))<=2:return
            self.clear()
    def draw(self,scene,pixels,items,t):
        self.pixels=pixels;self.received=t
        # Clear the pixels immediately, but keep the transparent window alive
        # across brief tracking gaps to avoid a hide/show cycle on each frame.
        if (not items and self.isVisible() and self.at==scene.pane
                and self.owner_hwnd==scene.hwnd and now()<getattr(self,'keep_until',0)):
            self.data=();self.update();return
        if items:self.keep_until=now()+.2
        self.present(scene,items)
        if items and self.isVisible():self.update()
    def paintEvent(self,event):
        p=QPainter(self)
        try:
            p.setCompositionMode(QPainter.CompositionMode_Source)
            p.fillRect(self.rect(),QColor(0,0,0,0))
            if not self.data or (self.owner_hwnd and not available(self.owner_hwnd)):return
            a=self.pixels;h,width=a.shape[:2]
            p.scale(1/self.devicePixelRatioF(),1/self.devicePixelRatioF())
            l,t=frame(self.handle)[:2];p.translate(self.at[0]-l,self.at[1]-t)
            p.drawImage(0,0,QImage(a.data,width,h,a.strides[0],QImage.Format_RGB32))
            p.setCompositionMode(QPainter.CompositionMode_SourceOver)
            for rect,font,flags,g,ja in self.data:
                p.fillRect(rect,g.bg)
                p.setPen(QColor('#161616' if g.light else '#fafafa'))
                p.setFont(font);p.drawText(rect,flags,ja)
            self.count+=1;self.lags.append((now()-self.received)*1000)
        finally:p.end()

def prioritize(rows):
    above=[row for row in rows if not row[0]][::-1]
    below=[row for row in rows if row[0]]
    return [side[i] for i in range(max(len(above),len(below)))
            for side in (above,below) if i<len(side)][:24]

def incoming(node,src,sc,st,title):
    # Check live bounds on both sides of the captured frame. Do not attach
    # a cached translation if QQ recycled the node or moved it mid-read.
    def coords():
        b=node.CurrentBoundingRectangle
        return b.left,b.top,b.right,b.bottom
    l,t,r,b=coords()
    x,y,right,bottom=sc.pane
    if l<x+2 or t<y+2 or r>right-2 or b>bottom-2 or r-l<10 or b-t<10:return
    if (node.CurrentName or '').strip()!=src:return
    packet=st.latest
    if not packet or title_key(packet,sc)!=title or coords()!=(l,t,r,b):return
    pixels=region(packet,sc)
    if pixels is None:return
    span=Span(src,(l-x,t-y,r-x,b-y),l>(x+right)//2,True)
    return Glyph(span,pixels)

class ReaderThread(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True);self.source=None;self.result=None;self.done=threading.Event()
        self.motion=0
    def run(self):
        comtypes.CoInitializeEx(0)
        try:
            cap=Capture()
            while not self.done.wait(.035):
                st=self.source
                if not st or not st.latest:continue
                before=st.latest
                try:
                    rows=[]
                    sc=cap.read(st.h,available,rows)
                    after=st.latest
                    if self.source is st and after:
                        if not sc:
                            self.result=(st,None,[],None,());continue
                        title=title_key(after,sc)
                        if title_key(before,sc)!=title:continue
                        tracks=bind(sc,before,after)
                        rows=prioritize(rows)
                        ahead=tuple(src for _,src,_ in rows)
                        self.result=(st,sc,tracks,title,ahead)
                        # Probe cached elements between expensive tree reads.
                        # This also recovers rows skipped by bind during motion.
                        todo=[(n,s) for _,s,n in rows if n is not None]
                        todo.extend((n,s.src) for (n,text,_),s in zip(cap.anchors,sc.spans)
                                    if text.strip()==s.src and not any(g.s==s for g in tracks))
                        until=now()+(.72 if tracks or todo else .08)
                        last=0;last_probe=0
                        while self.source is st and now()<until and not self.done.wait(.008):
                            pkt=st.latest
                            if not pkt or title_key(pkt,sc)!=title or frame(st.h)!=sc.window:break
                            if not todo or (last==pkt[0] and now()-last_probe<.055):continue
                            if last and now()-self.motion>.22:continue
                            last=pkt[0];last_probe=now()
                            for node,src in todo[:]:
                                try:g=incoming(node,src,sc,st,title)
                                except Exception:continue
                                if g is None:continue
                                todo.remove((node,src))
                                tracks=[g]+tracks
                                self.result=(st,sc,tracks,title,ahead)
                except Exception:cap.reset()
                before=after=None
        finally:comtypes.CoUninitialize()

class Engine:
    def __init__(self,app,demo=False):
        self.app=app;self.demo=demo;self.view=Surface();self.stream=None
        self.reader=ReaderThread();self.cache=Cache();self.mt=Translator(self.cache)
        self.check=0;self.fore=None;self.seen=None;self.seq=0;self.tracks=[];self.scene=None
        self.title=None;self.revision=0;self.ahead=()
        self.processing=deque(maxlen=600);self.events=deque(maxlen=600);self.error=''
        if not demo:
            if allow_cache():self.cache.enable(True)
            self.mt.worker.start();self.reader.start()
            self.tray=QSystemTrayIcon(QIcon(logo(40)),app)
            self.menu=QMenu();self.status=self.menu.addAction('等待 QQ');self.status.setEnabled(False)
            self.menu.addAction('退出图形原型',app.quit)
            self.tray.setContextMenu(self.menu);self.tray.setToolTip('Koto · 图形原型');self.tray.show()
        self.timer=QTimer();self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.poll);self.timer.start(5)
        app.aboutToQuit.connect(self.stop)
    def reset(self):
        self.view.clear();self.view.pixels=None;self.reader.source=None;self.reader.result=None
        if self.stream:self.stream.stop()
        self.stream=None;self.scene=None;self.tracks=[];self.seen=None;self.seq=0
        self.ahead=();self.mt.update(())
    def stop(self):
        self.timer.stop();self.reset()
        if not self.demo:
            self.tray.hide();self.reader.done.set();self.mt.halt.set();self.mt.wake.set()
            self.reader.join(1);self.mt.worker.join(1);self.cache.flush(True)
    def poll(self):
        try:self.tick()
        except Exception as e:
            self.error=type(e).__name__;self.reset();self.check=now()+2
            if self.demo:raise
            self.status.setText('已恢复原文 · '+self.error)
    def tick(self):
        h=self.stream.h if self.stream else u.GetForegroundWindow()
        if self.stream and not self.demo and (not available(h) or self.stream.closed):
            self.reset()
            return
        if not self.stream:
            if self.demo or now()<self.check:return
            self.check=now()+.35
            if not h or hwnd_class(h)!='Chrome_WidgetWin_1' or not is_qq(owner(h)) or not available(h):
                h=next((hw for hw in qq_windows() if available(hw)),None)
                if not h:return
            self.stream=Stream(h);self.reader.source=self.stream
            self.status.setText('正在定位聊天气泡')
        packet=self.stream.latest
        if not packet:return
        result=self.reader.result
        changed=result is not self.seen
        if changed and result and result[0] is self.stream:
            _,sc,tracks=result[:3];self.seen=result
            if not sc:
                self.scene=None;self.tracks=[];self.view.clear();return
            title=None if self.demo else result[3]
            if self.scene is None or sc.pane!=self.scene.pane or self.title!=title:self.tracks=[]
            self.scene=sc;self.title=title;self.tracks=merge_tracks(tracks,self.tracks)
            if not self.demo:
                self.ahead=result[4]
                self.mt.update(sc.spans,self.ahead)
        sc=self.scene
        if not sc or sc.window!=frame(h):
            self.view.clear();return
        if self.revision!=self.mt.revision:
            self.revision=self.mt.revision;changed=True
        if not changed and packet[0]==self.seq:return
        self.seq=packet[0];start=now()
        pixels=region(packet,sc)
        if pixels is None:self.view.clear();return
        if not self.demo and title_key(packet,sc)!=self.title:
            self.view.clear();self.tracks=[];self.mt.update(());return
        if not self.demo and self.view.pixels is not None and self.view.pixels.shape==pixels.shape:
            if cv2.norm(self.view.pixels[::8,::8],pixels[::8,::8],cv2.NORM_L1)>8000:
                self.reader.motion=now()
        elif not self.demo and not changed:self.reader.motion=now()
        if (not changed and self.view.isVisible() and self.view.pixels is not None
            and self.view.pixels.shape==pixels.shape and cv2.norm(self.view.pixels,pixels,cv2.NORM_INF)==0
            and u.GetWindow(h,3)==self.view.handle):return
        image=gray(pixels);items=[];placed=set();matches=[];lost=[];steps=[]
        for g in self.tracks:
            ja='こんにちは' if self.demo else self.mt.get(g.s.src)
            if not ja:continue
            y=g.locate(image,placed)
            if y is None:
                lost.append((g,ja));continue
            placed.add((g.x,y));steps.append(y-g.last);matches.append((g,ja,y))
        if steps and lost:
            # Repeated strings may steal one another's full match. Check
            # the clipped edge at the displacement of each reliable peer.
            for g,ja in lost+[(g,ja) for g,ja,_ in matches]:
                for step in dict.fromkeys(steps):
                    y=g.partial(image,step)
                    if y is not None and (g.x,y) not in placed:
                        placed.add((g.x,y));matches.append((g,ja,y));break
        for g,ja,y in matches:
            g.last=y
            rect=QRect(g.x,y,g.r-g.x,g.b-g.y)
            spec=typography(ja,rect.width(),rect.height()-4,u.GetDpiForWindow(h)/96)
            if spec and not any(rect.intersects(other[0]) for other in items):
                items.append((rect,*spec,g,ja))
        self.view.draw(sc,pixels.copy() if items else None,items,packet[3] if not changed else start)
        self.processing.append((now()-start)*1000)
        self.events.append((start,len(items),tuple(i[0].y() for i in items)))
        if not self.demo and changed:
            ready=sum(bool(self.mt.get(src)) for src in self.ahead)
            self.status.setText(f'显示 {len(items)} 条 · 屏幕外预译 {ready}/{len(self.ahead)}')

if __name__=='__main__':
    app=QApplication([]);app.setQuitOnLastWindowClosed(False)
    k=c.WinDLL('kernel32',use_last_error=True);k.CreateMutexW.restype=c.c_void_p
    mutex=k.CreateMutexW(None,False,'Local\\KotoQQMirror.v2')
    if c.get_last_error()==183:
        c.windll.user32.MessageBoxW(None,'请先从托盘退出正在运行的 Koto。','Koto',64)
    else:
        engine=Engine(app);app.exec()
