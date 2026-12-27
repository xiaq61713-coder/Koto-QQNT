import sys
sys.path.insert(0,'outputs/Koto')
from prism import *
from PySide6.QtWidgets import QWidget
from PySide6.QtGui import QFont
app=QApplication([]);app.setQuitOnLastWindowClosed(False)
class Demo(QWidget):
    y=100;switched=False
    def paintEvent(self,event):
        p=QPainter(self);p.scale(1/self.devicePixelRatioF(),1/self.devicePixelRatioF())
        p.fillRect(0,0,1200,1000,QColor('#eeeef2'))
        for i in range(3):
            y=self.y+90*i;x=60+180*(i%2)
            p.fillRect(6,y,8,2,QColor('#ff0000'))
            p.setPen(Qt.NoPen);p.setBrush(QColor('#ccebff' if i%2 else 'white'))
            p.drawRoundedRect(x-12,y-10,228,56,12,12)
            font=QFont('Microsoft YaHei');font.setPixelSize(22);p.setFont(font);p.setPen(QColor('#171717'))
            p.drawText(QRect(x,y,204,36),Qt.AlignVCenter,('新会话请勿匹配' if self.switched else '你好，世界！')+str(i%2 if '--repeat' in sys.argv else i))
        p.end()
def spin(ms):
    end=now()+ms/1000
    while now()<end:app.processEvents();time.sleep(.001)
d=Demo();d.setWindowFlags(Qt.FramelessWindowHint);d.resize(550,420);d.move(100,100);d.show();d.activateWindow();u.SetForegroundWindow(int(d.winId()));print([(s.geometry(),s.devicePixelRatio()) for s in app.screens()])
spin(350);h=int(d.winId());print('foreground',hwnd_class(u.GetForegroundWindow()));print('active',h==u.GetForegroundWindow(),frame(h))
e=Engine(app,True)
try:
    offscreen=h!=u.GetForegroundWindow()
    if offscreen:
        def render(sc,items):
            e.view.data=items;e.view.at=frame(e.view.handle)
            e.view.resize(d.size());e.view.grab()
        e.view.present=render
    st=e.stream=Stream(h,True);spin(500)
    print('frames',st.serial,st.closed);st.control.wait() if st.closed else None
    assert st.latest
    sc=Scene(h,frame(h),frame(h),tuple(Span('你好',(x,100+i*90,x+204,136+i*90),False,True) for i,x in enumerate([60,240,60])))
    ts=bind(sc,st.latest,st.latest);print('tracks',len(ts))
    e.reader.result=(st,sc,ts);spin(150)
    print(e.events,frame(e.view.handle),frame(h),available(h),e.view.isVisible())
    assert e.view.data
    assert e.view.data
    q=e.view.grab().toImage();print('composite',q.width(),q.height(),q.pixelColor(65,99).name())
    assert q.pixelColor(65,99).name()=='#ffffff'
    errors=[];drops=0;frames=0;last=0;ys=set();start=now()
    while now()-start<3:
        d.y=round(145+110*np.sin((now()-start)*5));d.update();spin(16)
        if e.seq==last:continue
        last=e.seq;frames+=1
        if len(e.view.data)!=3:
            if drops<4:
                a=region(st.latest,sc);y=int(np.argmax(a[:,8,2].astype(int)-a[:,8,0]));im=gray(a);g=ts[0]
                print(y,d.y,[z.locate(im) for z in ts],cv2.matchTemplate(im[:,58:122],g.key,cv2.TM_CCOEFF_NORMED).max(), cv2.mean(cv2.absdiff(im[y-2:y+38,58:266],g.patch)) if y>2 else None)
            drops+=1;continue
        a=e.view.pixels;y=int(np.argmax(a[:,8,2].astype(int)-a[:,8,0]))
        ys.add(y)
        errors.extend(abs(z[0].y()+2-y-i*90) for i,z in enumerate(e.view.data))
    print('samples',frames,'distinct',len(ys),'drops',drops,'max_error',max(errors,default=None),'ms_p95',np.percentile(e.processing,95),'callback_to_paint_p95',np.percentile(e.view.lags,95),'paint_count',e.view.count,'events',len(e.events))
    e.reader.result=(st,sc,[])
    d.y=100;d.update();spin(130)
    assert len(e.view.data)==3
    d.y=-8;d.update();spin(130)
    print('partial positions',[i[0].y() for i in e.view.data])
    assert sorted(i[0].y() for i in e.view.data)==[-10,80,170]
    d.y=100;d.update();spin(120)
    assert len(e.view.data)==3
    d.switched=True;d.update();spin(160);print('stale',len(e.view.data));assert not e.view.data
    assert len(ys)>45 and max(errors)<=2 and not drops
finally:e.stop();d.close();spin(250)
