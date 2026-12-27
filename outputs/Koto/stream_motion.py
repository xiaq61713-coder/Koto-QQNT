"""Small, time-based effects for the Koto reader. No screenshots or old chat frames."""
import ctypes as ct
import math
from time import monotonic as clock
from PySide6.QtCore import Qt,QTimer,QRectF,QPointF
from PySide6.QtGui import QPainter,QColor,QLinearGradient,QPen
from PySide6.QtWidgets import QWidget

def system_motion():
    enabled=ct.c_int(1)
    ct.windll.user32.SystemParametersInfoW(0x1042,0,ct.byref(enabled),0)
    return bool(enabled.value)

def ease(t):
    return 1-(1-max(0.,min(1.,t)))**3

def rounded(p,x,y,w,h,r,color):
    p.setPen(Qt.NoPen);p.setBrush(color)
    p.drawRoundedRect(QRectF(x,y,w,h),r,r)

class ActivityLine(QWidget):
    """An indeterminate highlight. It never estimates a completion percentage."""
    def __init__(self):
        super().__init__()
        self.setFixedHeight(2)
        self.start=None;self.enabled=True;self.busy=False
        self.timer=QTimer(self);self.timer.timeout.connect(self.update)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
    def set_busy(self,busy,enabled):
        if (busy,enabled)==(self.busy,self.enabled):return
        self.busy=busy;self.enabled=enabled
        self.start=clock() if busy else None
        self.sync()
    def sync(self):
        if self.busy and self.enabled and self.isVisible():self.timer.start(28)
        else:self.timer.stop()
        self.update()
    def showEvent(self,e):self.sync()
    def hideEvent(self,e):self.timer.stop()
    def paintEvent(self,e):
        p=QPainter(self)
        try:
            w=self.width()
            p.fillRect(self.rect(),QColor('#F2F2F2'))
            p.fillRect(0,1,w,1,QColor('#E1E3E5'))
            if not self.busy or not self.enabled:return
            elapsed=clock()-self.start-.085
            if elapsed<0:return
            p.setOpacity(min(1.,elapsed/.14))
            span=max(70,w*.45)
            x=(elapsed/1.32%1)*(w+span)-span
            grad=QLinearGradient(x,0,x+span,0)
            for t,color in [(0,'#00A1FF'),(.6,'#1CA6FF'),(.83,'#62CAFF'),(1,'#198BF3')]:
                c=QColor(color)
                if t in (0,1):c.setAlpha(0)
                grad.setColorAt(t,c)
            p.fillRect(self.rect(),grad)
        finally:p.end()

class ChangeCover(QWidget):
    """Neutral, transient placeholder. Never blend the two conversations."""
    def __init__(self,parent):
        super().__init__(parent)
        self.begin=None;self.end=None;self.enabled=True
        self.avatar_radius=20;self.bubble_radius=8;self.tint='#CCEBFF';self.gap=16
        self.timer=QTimer(self);self.timer.timeout.connect(self.advance)
        self.hide()
    def configure(self,group):
        if self.group==group:return
        self.group=group;self.update()
    def start(self,enabled,group=True):
        self.group=group
        self.begin=clock();self.end=None;self.enabled=enabled
        self.setAttribute(Qt.WA_TransparentForMouseEvents,False)
        self.show();self.raise_();self.update()
        if enabled:self.timer.start(32)
        else:self.timer.stop()
    def reveal(self):
        if self.begin is None or self.end is not None:return
        if not self.enabled or not self.isVisible():self.clear();return
        self.end=clock()
        self.setAttribute(Qt.WA_TransparentForMouseEvents,True)
        self.timer.start(16);self.update()
    def clear(self):
        self.begin=self.end=None;self.timer.stop();self.hide()
    def advance(self):
        if self.end is not None and clock()-self.end>=.155:self.clear()
        else:self.update()
    def paintEvent(self,e):
        p=QPainter(self)
        try:
            now=clock();elapsed=now-(self.begin or now)
            alpha=1-ease((now-self.end)/.155) if self.end is not None else 1.
            p.setOpacity(alpha);p.fillRect(self.rect(),QColor('#F2F2F2'))
            p.setRenderHint(QPainter.Antialiasing)
            w=self.width();y=17
            if self.group is None:
                # Avoid using the previous conversation's bubble arrangement
                # during the brief interval before QQ publishes new bounds.
                for j in range(3):
                    wave=math.sin(elapsed*11-j*.9) if self.enabled else 0
                    p.setOpacity(alpha*(.6+.3*wave))
                    rounded(p,w/2-14+j*11,self.height()/2-3-2*wave,6,6,3,QColor('#90B9D9'))
                return
            for i in range(max(1,self.height()//55+1)):
                if y>=self.height():break
                own=i%6==3 if self.group else i%5 in (1,2)
                bw=max(72,min(290,(w-108)*(.63,.38,.55,.78,.44)[i%5]))
                x=w-64-bw if own else 68
                ax=w-56 if own else 20
                a=ease((elapsed-.035-i*.026)/.21) if self.enabled else 1
                if not a:break
                p.setOpacity(a*alpha)
                pulse=.5+.5*math.sin(5*elapsed-i*.65) if self.enabled else .5
                y0=y+(1-a)*5
                rounded(p,ax,y0,39,39,self.avatar_radius,QColor('#E2E6EA'))
                if self.group and not own:
                    rounded(p,x,y0+3,(54,72,39,58)[i%4],7,3.5,QColor('#DFE3E7'))
                    y0+=19
                rounded(p,x,y0,bw,39,self.bubble_radius,QColor(self.tint if own else '#FFFFFF'))
                p.setOpacity(alpha*a*(.52+.38*pulse))
                rounded(p,x+13,y0+15,bw*.66,8,4,QColor(self.tint).darker(108) if own else QColor('#E3E8EE'))
                y+=self.gap+(61 if self.group and not own else 40)
        finally:p.end()

class RowMotion:
    """One clock for visible row changes. A long translation only repaints its own dots."""
    def __init__(self,view):
        self.view=view;self.enabled=system_motion()
        self.timer=QTimer(view);self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.reset()
    def reset(self):
        self.timer.stop();self.arrived={};self.resolved={};self.ticks={};self.photos={}
        self.offset=0;self.slide=0;self.preview=None;self.dots=[];self.flow={}
    def stop_moving(self):
        self.slide=0;self.offset=0;self.arrived.clear();self.preview=None;self.flow.clear()
    def animate(self):
        if self.enabled and self.view.isVisible() and not self.view.interactive:
            if self.timer.interval()!=16 or not self.timer.isActive():self.timer.start(16)
    def tick(self):
        v=self.view
        if not self.enabled or not v.isVisible() or v.interactive:
            self.reset();return
        now=clock()
        was_active=bool(self.slide or self.arrived or self.resolved or self.ticks or self.preview or self.flow or self.photos)
        if self.flow:
            self.remaining=1-ease((now-self.began)/.16)
            if not self.remaining:self.flow.clear()
        if self.slide:
            self.offset=round(self.distance*(1-ease((now-self.slide)/.17)))
            if now-self.slide>=.17:self.offset=0;self.slide=0
        if self.preview and now-self.preview[0]>=.18:self.preview=None
        for group in (self.arrived,self.resolved,self.ticks,self.photos):
            for uid,start in list(group.items()):
                if now-start>=.19:del group[uid]
        if was_active:
            v.viewport().update()
        elif self.dots:
            if self.timer.interval()!=48:self.timer.setInterval(48)
            for rect in self.dots:v.viewport().update(rect)
        else:self.timer.stop()
    def translation(self,p,rect,own):
        p.setPen(Qt.NoPen)
        now=clock()
        moving=self.enabled and not self.view.interactive and self.view.isVisible()
        if moving:
            self.dots.append(rect)
            if not self.timer.isActive():self.timer.start(48)
        for j in range(3):
            phase=(now*1.12-j*.14)%1 if moving else .25
            lift=max(0,math.sin(phase*math.tau))
            c=QColor('#168BE1' if own else '#6587A0');c.setAlphaF(.35+.52*lift)
            p.setBrush(c)
            p.drawEllipse(QPointF(rect.left()+7+j*10,rect.center().y()+1-2.4*lift),2.65,2.65)
    def loading_image(self,p,rect,partial):
        # Use the same timer as pending translations. No per-image widgets.
        if self.view.zoom:return
        if not rect.intersects(self.view.viewport().rect()) and not self.view.interactive:return
        moving=self.enabled and not self.view.interactive and self.view.isVisible()
        if moving:
            self.dots.append(rect)
            if not self.timer.isActive():self.timer.start(48)
        phase=clock()%1 if moving else .42
        p.save()
        if not partial:
            left=rect.left()-rect.width()*.65+rect.width()*phase*1.8
            glow=QLinearGradient(left,rect.top(),left+rect.width()*.65,rect.top()+rect.height()*.24)
            glow.setColorAt(0,QColor('#E5EDF5'));glow.setColorAt(.5,QColor('#F9FCFF'))
            glow.setColorAt(1,QColor('#E5EDF5'))
            rounded(p,rect.x(),rect.y(),rect.width(),rect.height(),6,glow)
        else:
            rounded(p,rect.x(),rect.y(),rect.width(),rect.height(),5,QColor(12,32,52,60))
        center=QRectF(rect).center()
        size=min(18.,rect.width()*.6,rect.height()*.6)
        ring=QRectF(center.x()-size/2,center.y()-size/2,size,size)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255,255,255,90) if partial else QColor('#D0E3F4'),2))
        p.drawEllipse(ring)
        p.setPen(QPen(QColor('#FFFFFF' if partial else '#399CF1'),2,Qt.SolidLine,Qt.RoundCap))
        p.drawArc(ring,int((90-360*phase)*16),-16*116)
        p.restore()
    def zoom_frame(self,dest):
        if not self.preview:return QRectF(dest),1
        start,src=self.preview
        a=ease((clock()-start)/.18)
        return QRectF(*(s+(t-s)*a for s,t in zip(src.getRect(),dest.getRect()))),a
