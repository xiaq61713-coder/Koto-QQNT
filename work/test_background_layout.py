"""UI exercise with synthetic conversations, real owned Qt windows and a stopped reader."""
import sys,time
sys.path[:0]=['outputs/Koto','outputs/Koto/lib']
from stream_view import *
from stream_source import Msg
import stream_view as sv
from unittest.mock import patch
app=QApplication([]);app.setQuitOnLastWindowClosed(False)
c=Controller(app);c.timer.stop();c.feed.stop.set();c.feed.wake.set();c.feed.thread.join(2)
w=QWidget(None,Qt.Tool|Qt.FramelessWindowHint|Qt.WindowDoesNotAcceptFocus)
w.setAttribute(Qt.WA_ShowWithoutActivating);w.setGeometry(40,60,838,620);w.show();app.processEvents()
h=int(w.winId());win=frame(h);x,y,r,b=win;scale=u.GetDpiForWindow(h)/96
px=lambda n:round(n*scale)
direct=(x+px(235),y+px(85),r-px(7),b-px(130))
group=(direct[0],direct[1],r-px(184),direct[3])
rows=(Msg('1','Test','A'),Msg('2','Test','B'))
s=(h,'demo',win,direct,rows)
c.feed.snap=s;c.feed.hwnd=h
v=c.view
def spin(d):
    t=time.monotonic()+d
    while time.monotonic()<t:app.processEvents();time.sleep(.003)
try:
 with patch.object(u,'GetForegroundWindow',return_value=h) as front,patch.object(u,'GetAsyncKeyState',return_value=0) as down,patch.object(sv,'cursor',return_value=(x+px(120),y+px(145))):
    c.poll();spin(.04)
    assert v.isVisible() and not v.list.group and v.list.layoutrows[0][-1]==0
    for k,(pane,kind) in enumerate(((group,True),(direct,False),(group,True))):
        c.feed.moving_until=0
        down.return_value=0x8000;c.poll();spin(.02)
        assert c.waiting and v.cover.isVisible() and v.cover.group is None
        down.return_value=0;c.poll()
        epoch=c.feed.generation
        c.feed.preview=(epoch-1,h,win,pane,kind);c.poll()
        assert v.cover.group is None
        c.feed.preview=(epoch,h,win,pane,kind);c.poll();spin(.31)
        assert v.cover.group==kind and frame(v.handle)==pane,(kind,frame(v.handle),pane)
        v.grab().save('work/cover_group.png' if kind else 'work/cover_private.png')
        s=(h,'chat'+str(k),win,pane,rows)
        c.feed.snap=s;c.poll();spin(.22)
        assert not c.waiting and v.list.group==kind and v.list.layoutrows[0][-1]==(21 if kind else 0)
        assert frame(v.handle)==pane and not v.cover.isVisible()
    print('PASS private/group geometry, early placement, labels, stale response rejection')
    front.return_value=9876543
    down.return_value=0x8000
    with patch.object(sv,'hwnd_class',return_value='Other'),patch.object(c.mt,'update') as mt:
        c.feed.snap=s[:-1]+(rows+(Msg('3','Test','新消息'),),)
        c.poll();spin(.06)
        assert not c.feed.paused and c.feed.background and not c.waiting and not c.clicked
        assert v.isVisible() and u.GetWindow(v.handle,4)==h and v.list.rows[-1].uid=='3'
        assert mt.called and mt.call_args.args[0][-1].uid=='3' and c.background_reads==1
        assert not c.job and not c.photo_job
        c.load()
        job=c.job
        job.notify('history',(Msg('0','Other','earlier'),)+c.rows)
        c.poll();assert c.rows[0].uid=='0' and not job.cancel.is_set()
        job.done.set();c.poll()
        assert not c.job
        with patch.object(u,'IsIconic',return_value=True):
            c.poll();assert c.feed.paused and not v.isVisible()
        down.return_value=0;front.return_value=h;c.poll()
        c.feed.snap=(h,s[1],win,group,c.rows);c.poll();spin(.04)
        assert not c.feed.paused and not c.feed.background and v.isVisible()
        print('PASS background read, translation queue, owner, inactive clicks, history output, minimize/resume')
finally:c.finish();w.close()
