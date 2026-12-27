import sys,time
sys.path[:0]=['outputs/Koto','outputs/Koto/lib']
from stream_view import *
import stream_view as sv
from stream_source import Msg
from unittest.mock import patch
app=QApplication([]);app.setQuitOnLastWindowClosed(False)
c=Controller(app);c.timer.stop();c.feed.stop.set();c.feed.wake.set();c.feed.thread.join(2)
w=QWidget(None,Qt.Tool|Qt.FramelessWindowHint|Qt.WindowDoesNotAcceptFocus)
w.setAttribute(Qt.WA_ShowWithoutActivating);w.setGeometry(60,80,500,400);w.show();app.processEvents()
h=int(w.winId());l,t,r,b=frame(h);rows=(Msg('1','A','OK'),Msg('2','B','OK'))
rect=(l+120,t+70,r-10,b-75)
s=(h,'demo',frame(h),rect,rows)
c.feed.snap=s;c.feed.hwnd=h;c.feed.paused=False
try:
 with patch.object(u,'GetForegroundWindow',return_value=h),patch.object(u,'GetAsyncKeyState',return_value=0) as down,patch.object(sv,'cursor',return_value=(l+40,t+20)) as pt:
  c.poll();app.processEvents()
  assert c.view.isVisible()
  for j in range(10):
   down.return_value=0x8000;c.poll()
   assert c.view.isVisible() and not c.waiting
   c.follow.moved(None,10,h,0,0,0,0)
   u.SetWindowPos(h,None,l+5*j,t+3*j,0,0,0x215);app.processEvents();c.poll()
   assert c.view.isVisible() and frame(c.view.handle)==place(s,frame(h))
   down.return_value=0;c.feed.snap=None;c.follow.moved(None,11,h,0,0,0,0);c.poll()
   assert c.view.isVisible()
   c.feed.moving_until=0;c.poll();assert c.view.isVisible()
   c.feed.snap=s;c.poll()
   with patch.object(u,'GetForegroundWindow',return_value=None):
    c.poll();assert c.view.isVisible()
   c.poll()
   assert u.GetWindow(c.view.handle,4)==h
   with patch.object(u,'SetWindowPos',return_value=0):
    c.view.show_at(h,(l+190,t+70,r-10,b-75))
    assert c.view.isVisible()
   c.poll()
  pt.return_value=(l+90,t+150);down.return_value=0x8000;c.poll()
  assert c.waiting and c.view.isVisible() and c.view.cover.isVisible()
  assert u.GetWindow(c.view.handle,4)==h
  old_epoch=c.feed.generation
  down.return_value=0;c.poll()
  c.feed._snapshot=(old_epoch,(h,'stale',frame(h),rect,rows))
  c.poll();assert c.waiting and c.view.cover.isVisible() and c.current==s
  fresh=(h,'next',frame(h),place(s,frame(h)),(Msg('3','C','hello'),))
  c.feed.snap=fresh;c.poll()
  assert not c.waiting and c.rows==fresh[-1]
  until=time.monotonic()+.24
  while time.monotonic()<until:app.processEvents();time.sleep(.005)
  assert not c.view.cover.isVisible() and not c.view.cover.timer.isActive()
  assert c.view.isVisible() and u.GetWindow(c.view.handle,4)==h
  # Rapid second switch while the reveal is still in progress.
  for j in range(3):
   down.return_value=0x8000;c.poll()
   assert c.waiting and c.view.cover.isVisible()
   down.return_value=0;c.poll()
   c.feed.snap=(h,'sample'+str(j),frame(h),fresh[3],(Msg(str(j+10),'C','hello'),))
   c.poll()
   assert not c.waiting and c.rows[-1].uid==str(j+10)
  c.animations.setChecked(False)
  assert not c.view.list.motion.enabled and not c.view.cover.timer.isActive()
  down.return_value=0x8000;c.poll()
  assert c.view.cover.isVisible() and not c.view.cover.timer.isActive()
  down.return_value=0;c.poll()
  c.switch_time-=2;c.poll()
  assert not c.view.isVisible() and not c.view.cover.isVisible() and not u.GetWindow(c.view.handle,4)
  print(dict(c.view.totals))
  assert c.view.totals['Show']==1
  print('PASS press, move, release, missing snapshot x10, chat switch retains owner, ignores stale reads and reveals fresh rows')
finally:c.finish();w.close()
