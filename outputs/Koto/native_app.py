"""Koto's native mode: a click-through, non-activating local translation layer."""
import sys,os,time,json,ctypes as c
from pathlib import Path
from ctypes import wintypes as w
from native_view import LiveReader,Translator,frame,inside,hwnd_class,is_qq,owner,u
from local_cache import Cache
from design import QApplication,QWidget,Qt,QIcon,logo,QTimer,QSystemTrayIcon,QMenu,QPainter,QColor,QRect,QFont,QFontMetrics,QMessageBox,QPoint

u.SetWindowPos.argtypes=[w.HWND,w.HWND,c.c_int,c.c_int,c.c_int,c.c_int,w.UINT]
u.GetWindowLongW.argtypes=[w.HWND,c.c_int]
u.WindowFromPoint.argtypes=[w.POINT]
u.WindowFromPoint.restype=w.HWND
u.GetAncestor.argtypes=[w.HWND,w.UINT]
u.GetAncestor.restype=w.HWND
u.GetWindow.argtypes=[w.HWND,w.UINT]
u.GetWindow.restype=w.HWND
u.SetPropW.argtypes=[w.HWND,w.LPCWSTR,w.HANDLE]
def above(layer,h):
    a=h
    for _ in range(60):
        a=u.GetWindow(a,3)
        if not a:return False
        if a==layer:return True
    return False
SETTINGS=Path(__file__).with_name('preferences.json')
def allow_cache():
    try:return json.loads(SETTINGS.read_text('utf-8-sig')).get('cache',True) is True
    except Exception:return not SETTINGS.exists()
def cursor():
    pt=w.POINT()
    if u.GetCursorPos(c.byref(pt)):return pt.x,pt.y
    return -1,-1
from functools import lru_cache

@lru_cache(maxsize=384)
def typography(txt,width,height,scale):
    flags=int(Qt.TextWrapAnywhere)|int(Qt.AlignLeft)|int(Qt.AlignVCenter)
    normal=max(12,min(round(15*scale),round(height*.72)))
    minimum=max(11,round(10*scale))
    # Fit within the original text box. Never extend into a bubble corner.
    for stretch in (100,88,76,66):
        for size in range(normal,min(minimum,normal)-1,-1):
            ft=QFont('Yu Gothic UI');ft.setPixelSize(size)
            ft.setStretch(stretch);ft.setWeight(QFont.Weight.Normal)
            fm=QFontMetrics(ft)
            fit=fm.boundingRect(QRect(0,0,width,height+4),flags,txt)
            if fit.height()<=height+4 and fit.width()<=width:
                return ft,flags
    return None

def content_rect(item,txt,span_width,scale=1.0):
    l,t,r,b=item.rect
    extra=min(round(3*scale),l,span_width-r) if item.extend else 0
    rect=QRect(l-extra,t-2,r-l+extra*2,b-t+4)
    spec=typography(txt,rect.width(),b-t,scale)
    if not spec:return
    ft,flags=spec
    return rect,ft,flags

class Layer(QWidget):
    def __init__(self):
        super().__init__(None,Qt.Tool|Qt.FramelessWindowHint|Qt.WindowDoesNotAcceptFocus|Qt.WindowTransparentForInput|Qt.NoDropShadowWindowHint|Qt.WindowStaysOnTopHint)
        self.setWindowTitle('Koto · 原生译文')
        for a in (Qt.WA_TranslucentBackground,Qt.WA_ShowWithoutActivating,Qt.WA_TransparentForMouseEvents,Qt.WA_NoSystemBackground):
            self.setAttribute(a,True)
        self.setFocusPolicy(Qt.NoFocus)
        self.data=();self.size_px=(1,1);self.at=None;self.owner_hwnd=0
        self.handle=int(self.winId())
        self.zcheck=0
    def clear(self):
        if self.isVisible():self.hide()
        self.at=None;self.data=();self.owner_hwnd=0
    def present(self,scene,paint):
        h=scene.hwnd;x,y,r,b=scene.pane
        if (not paint or u.GetForegroundWindow()!=h or u.IsIconic(h) or frame(h)!=scene.window
                or not inside(scene.pane,scene.window) or b-y<45 or r-x<150):
            self.clear();return
        changed=self.data!=paint or self.at!=scene.pane or self.owner_hwnd!=h
        self.data=paint;self.size_px=(r-x,b-y)
        fix=False
        if time.monotonic()>self.zcheck:
            self.zcheck=time.monotonic()+.18
            fix=not u.IsWindowVisible(self.handle) or not (u.GetWindowLongW(self.handle,-20)&8)
        if fix or self.at!=scene.pane or self.owner_hwnd!=h or not self.isVisible():
            changed=True
            self.owner_hwnd=h;self.at=scene.pane
            # Only move Koto's transparent window. Never modify QQ's order,
            # placement, style, focus, input, clipboard or messages.
            if not self.isVisible():
                self.show()
            self.handle=int(self.winId())
            if u.GetForegroundWindow()!=h or not u.SetWindowPos(self.handle,-1,x,y,r-x,b-y,0x210):
                self.clear();return
            if max(abs(a-b) for a,b in zip(frame(self.handle),scene.pane))>2 or u.GetForegroundWindow()!=h:
                self.clear();return
        if changed:self.update()
    def paintEvent(self,event):
        p=QPainter(self)
        try:
            p.setCompositionMode(QPainter.CompositionMode_Source)
            p.fillRect(self.rect(),QColor(0,0,0,0))
            p.setCompositionMode(QPainter.CompositionMode_SourceOver)
            if self.owner_hwnd and u.GetForegroundWindow()!=self.owner_hwnd:return
            width,height=self.size_px
            left,top,_,_=frame(self.handle)
            p.scale(1/self.devicePixelRatioF(),1/self.devicePixelRatioF())
            if self.at:p.translate(self.at[0]-left,self.at[1]-top)
            p.setRenderHint(QPainter.Antialiasing)
            for rect,ft,flags,own,txt in self.data:
                # QQ desktop light theme, sampled on the original bubble interior.
                # Only cover the old glyphs. The outer bubble belongs to QQ.
                p.fillRect(rect,QColor('#CCEBFF' if own else '#FFFFFF'))
                p.setPen(QColor('#171717'));p.setFont(ft)
                p.drawText(rect,flags,txt)
        finally:p.end()

class Native:
    def __init__(self,app):
        self.app=app;self.layer=Layer();self.reader=LiveReader()
        self.cache=Cache()
        if allow_cache():self.cache.enable(True)
        self.mt=Translator(self.cache)
        self.epoch=0;self.active=0;self.candidate=None;self.bound=None;self.prev=None;self.paint=()
        self.sleep_until=0;self.closed=False
        self.tray=QSystemTrayIcon(QIcon(logo(40)),app)
        self.menu=QMenu()
        self.menu.addSection('Koto   ·   原生模式')
        self.status=self.menu.addAction('等待 QQ');self.status.setEnabled(False)
        self.menu.addSeparator()
        self.on=self.menu.addAction('显示日语译文');self.on.setCheckable(True);self.on.setChecked(True)
        self.hover=self.menu.addAction('悬停查看原文');self.hover.setCheckable(True);self.hover.setChecked(False)
        self.smooth=self.menu.addAction('快速滚动时暂显原文');self.smooth.setCheckable(True);self.smooth.setChecked(True)
        self.menu.addAction('重新连接 QQ',self.reconnect)
        self.menu.addSeparator()
        self.menu.addAction('使用说明',lambda:os.startfile(str(SETTINGS.parent.parent/'使用说明.txt')))
        self.menu.addAction('退出 Koto',self.app.quit)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self.activated)
        self.tray.setToolTip('Koto · 原生模式｜单击恢复日语，右键设置')
        self.tray.show()
        self.reader.worker.start();self.mt.worker.start()
        self.timer=QTimer();self.timer.setTimerType(Qt.PreciseTimer);self.timer.timeout.connect(self.tick);self.timer.start(9)
        self.app.aboutToQuit.connect(self.stop)
    def activated(self,reason):
        if reason==QSystemTrayIcon.Trigger:self.reconnect()
    def reconnect(self):
        self.on.setChecked(True);self.candidate=None;self.reset()
    def stop(self):
        if self.closed:return
        self.closed=True;self.timer.stop();self.layer.clear();self.tray.hide()
        self.reader.halt.set();self.reader.request.set()
        self.mt.halt.set();self.mt.wake.set()
        self.reader.worker.join(1.4);self.mt.worker.join(1.4);self.cache.flush(True)
    def reset(self,h=0):
        self.epoch+=1;self.active=h;self.prev=None;self.bound=frame(h) if h else None
        self.paint=();self.layer.clear();self.mt.update(())
        self.reader.focus(h,self.epoch)
    def tick(self):
        try:self.poll()
        except Exception:
            self.reset();self.status.setText('等待 QQ 窗口稳定')
        state=(self.active!=0, bool(self.reader.result),len(self.paint),len(self.layer.data),self.mt.failed)
        if getattr(self,'last_state',None)!=state:
            self.last_state=state
            for key,v in zip(('Active','Read','Layout','Paint','Failed'),state):
                u.SetPropW(self.layer.handle,'Koto'+key,int(v)+1)
            self.tray.setToolTip('Koto · '+self.status.text()+f' · {state[3]} 处译文')
    def poll(self):
        now=time.monotonic();h=u.GetForegroundWindow()
        if not self.on.isChecked() or not h or u.IsIconic(h) or not u.IsWindowVisible(h):
            if self.active:self.reset()
            self.status.setText('原文模式' if not self.on.isChecked() else '等待 QQ')
            return
        if h!=self.active:
            if self.active:self.reset()
            candidate=(h,owner(h))
            if self.candidate!=candidate:
                self.candidate=candidate
                self.allowed=hwnd_class(h)=='Chrome_WidgetWin_1' and is_qq(candidate[1])
            if not self.allowed:
                self.status.setText('等待 QQ 回到前台');return
            self.reset(h)
        click=False
        if u.GetAsyncKeyState(1)&0x8000:
            mx,my=cursor()
            click=not self.prev or mx<self.prev[0].pane[0] or my<self.prev[0].pane[1]
        if frame(h)!=self.bound or click:
            self.layer.clear();self.sleep_until=now+.04
            if self.reader.target[0]:
                self.epoch+=1;self.reader.focus(0,self.epoch)
            self.prev=None;self.bound=frame(h);return
        if now<self.sleep_until:return
        if not self.reader.target[0]:self.reset(h)
        read=self.reader.result
        if not read or read[0]!=(h,self.epoch) or not read[1] or now-read[3]>1.35:
            self.layer.clear();self.status.setText('等待读取聊天区');return
        _,scene,_,_=read
        if scene.window!=self.bound or scene.hwnd!=h:self.layer.clear();return
        self.mt.update(scene.spans)
        if self.mt.failed:self.status.setText('翻译模型重试中')
        else:self.status.setText('本机离线翻译 · 只读')
        x,y,r,b=scene.pane
        answers=tuple(self.mt.get(s.src) for s in scene.spans)
        sig=(scene,answers)
        if self.prev!=sig:
            paints=[]
            for s,txt in zip(scene.spans,answers):
                if not txt or txt==s.src:continue
                fit=content_rect(s,txt,r-x,self.layer.devicePixelRatioF())
                if fit:paints.append((*fit,s.own,txt))
            self.paint=tuple(paints);self.prev=sig
        if self.smooth.isChecked() and now-self.reader.jump<.105:
            if self.layer.data:
                self.layer.data=();self.layer.update()
            return
        paint=self.paint
        if self.hover.isChecked() and paint:
            mx,my=cursor()
            paint=tuple(i for i in paint if not i[0].adjusted(-4,-3,4,3).contains(mx-x,my-y))
        self.layer.present(scene,paint)
