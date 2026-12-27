import sys,time
sys.path[:0]=['outputs/Koto','outputs/Koto/lib']
from stream_view import *
from stream_source import Msg
app=QApplication([]);app.setQuitOnLastWindowClosed(False)
c=Controller(app);c.timer.stop();v=c.view
w=QWidget(None,Qt.Tool|Qt.FramelessWindowHint|Qt.WindowDoesNotAcceptFocus)
w.setAttribute(Qt.WA_ShowWithoutActivating)
w.setGeometry(60,80,450,370);w.show();app.processEvents()
h=int(w.winId());l,t,r,b=frame(h)
rect=l+42,t+46,r-20,b-42
c.follow.bind((h,'demo',frame(h),rect,()))
v.show_at(h,rect);app.processEvents()
v.list.setrows(tuple(Msg(str(i),'A','你好') for i in range(200)),True)
def spin(d):
 end=time.perf_counter()+d
 while time.perf_counter()<end:app.processEvents();time.sleep(.001)
spin(.2)
dur=[]
try:
 for i in range(45):
    t0=time.perf_counter()
    u.SetWindowPos(h,None,l+3*i,t+i,0,0,0x215)
    target=place(c.follow.snap,frame(h))
    while time.perf_counter()-t0<.07 and frame(v.handle)!=target:spin(.001)
    if frame(v.handle)==target:dur.append((time.perf_counter()-t0)*1000)
    spin(.012)
 print('hook',bool(c.follow.hook),'tracked',len(dur),'max ms',round(max(dur),2))
 assert len(dur)>=44
 bar=v.list.verticalScrollBar();start=bar.value()
 from PySide6.QtGui import QWheelEvent
 e=QWheelEvent(QPointF(70,120),QPointF(70,120),QPoint(0,0),QPoint(0,120),Qt.NoButton,Qt.NoModifier,Qt.ScrollUpdate,False)
 app.sendEvent(v.list.viewport(),e)
 print('wheel immediately',start-bar.value());assert start-bar.value()==102
finally:
 c.finish();w.close()
